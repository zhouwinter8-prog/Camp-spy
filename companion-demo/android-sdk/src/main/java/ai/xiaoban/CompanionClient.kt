package ai.xiaoban

import okhttp3.Call
import okhttp3.Callback
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.BufferedSource
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException

data class CompanionEvent(val name: String, val json: JSONObject) {
    val type: String get() = json.optString("type", name)
}

data class ConversationMessage(
    val conversation: String,
    val message: String,
    val mode: String = "listen",
    val activity: String = "companion",
    val agent: String = "companion"
)

/** Native Android transport for the single-user Companion API. */
class CompanionClient(
    apiBaseUrl: String,
    private val http: OkHttpClient = OkHttpClient.Builder().build()
) {
    private val base = apiBaseUrl.trimEnd('/') + "/"
    private val jsonType = "application/json; charset=utf-8".toMediaType()

    init {
        require(base.endsWith("/api/v1/")) { "API 地址必须以 /api/v1/ 结尾" }
        require(base.startsWith("https://") || Regex("^http://(127\\.0\\.0\\.1|localhost)(:\\d+)?/").containsMatchIn(base)) {
            "远程 App API 必须使用 HTTPS"
        }
    }

    private fun request(path: String): Request.Builder = Request.Builder().url(base + path.trimStart('/'))

    fun capabilities(callback: (Result<JSONObject>) -> Unit): Call = getJson("capabilities", callback)
    fun voiceStatus(callback: (Result<JSONObject>) -> Unit): Call = getJson("voice/status", callback)
    fun callStatus(callback: (Result<JSONObject>) -> Unit): Call = getJson("call/status", callback)

    fun getJson(path: String, callback: (Result<JSONObject>) -> Unit): Call {
        val call = http.newCall(request(path).get().build())
        executeJson(call, callback)
        return call
    }

    fun transcribe(audio: ByteArray, mimeType: String, callback: (Result<JSONObject>) -> Unit): Call {
        val body = audio.toRequestBody(mimeType.toMediaType())
        val call = http.newCall(request("voice/transcribe").post(body).build())
        executeJson(call, callback)
        return call
    }

    fun history(conversation: String, callback: (Result<JSONArray>) -> Unit): Call {
        val body = JSONObject().put("conversation", conversation).toString().toRequestBody(jsonType)
        val call = http.newCall(request("history").post(body).build())
        call.enqueue(object : Callback {
            override fun onFailure(call: Call, error: IOException) = callback(Result.failure(error))
            override fun onResponse(call: Call, response: okhttp3.Response) {
                response.use {
                    val text = response.body?.string().orEmpty()
                    if (!response.isSuccessful) callback(Result.failure(IOException("HTTP ${response.code}: ${errorText(text)}")))
                    else try { callback(Result.success(JSONArray(text))) } catch (error: Throwable) { callback(Result.failure(error)) }
                }
            }
        })
        return call
    }

    fun clearHistory(conversation: String, callback: (Result<JSONObject>) -> Unit): Call {
        val body = JSONObject().put("conversation", conversation).toString().toRequestBody(jsonType)
        val call = http.newCall(request("history").delete(body).build())
        executeJson(call, callback)
        return call
    }

    fun chat(message: ConversationMessage, onEvent: (CompanionEvent) -> Unit, onError: (Throwable) -> Unit = {}): Call {
        val payload = JSONObject()
            .put("conversation", message.conversation)
            .put("message", message.message)
            .put("mode", message.mode)
            .put("activity", message.activity)
            .put("agent", message.agent)
        return stream("chat", payload, onEvent, onError)
    }

    fun synthesize(
        text: String,
        style: String = "gentle",
        expression: String = "soft",
        onChunk: (CompanionEvent) -> Unit,
        onError: (Throwable) -> Unit = {}
    ): Call = stream("tts", JSONObject().put("text", text).put("style", style).put("expression", expression), onChunk, onError)

    fun connectRealtime(listener: WebSocketListener): WebSocket = http.newWebSocket(
        Request.Builder().url(base.replaceFirst(Regex("^http"), "ws") + "call/live").build(), listener
    )

    fun sendControl(socket: WebSocket, type: String, value: Any? = null): Boolean {
        val message = JSONObject().put("type", type)
        when (value) {
            is Boolean -> message.put(if (type == "mute") "muted" else "active", value)
            is String -> message.put("profile", value)
        }
        return socket.send(message.toString())
    }

    private fun postJson(path: String, payload: JSONObject, callback: (Result<JSONObject>) -> Unit): Call {
        val body = payload.toString().toRequestBody(jsonType)
        val call = http.newCall(request(path).post(body).build())
        executeJson(call, callback)
        return call
    }

    private fun executeJson(call: Call, callback: (Result<JSONObject>) -> Unit) {
        call.enqueue(object : Callback {
            override fun onFailure(call: Call, error: IOException) = callback(Result.failure(error))
            override fun onResponse(call: Call, response: okhttp3.Response) {
                response.use {
                    val text = response.body?.string().orEmpty()
                    if (!response.isSuccessful) callback(Result.failure(IOException("HTTP ${response.code}: ${errorText(text)}")))
                    else try { callback(Result.success(JSONObject(text))) } catch (error: Throwable) { callback(Result.failure(error)) }
                }
            }
        })
    }

    private fun stream(path: String, payload: JSONObject, onEvent: (CompanionEvent) -> Unit, onError: (Throwable) -> Unit): Call {
        val body = payload.toString().toRequestBody(jsonType)
        val call = http.newCall(request(path).post(body).header("Accept", "text/event-stream").build())
        call.enqueue(object : Callback {
            override fun onFailure(call: Call, error: IOException) { if (!call.isCanceled()) onError(error) }
            override fun onResponse(call: Call, response: okhttp3.Response) {
                response.use {
                    try {
                        if (!response.isSuccessful) throw IOException("HTTP ${response.code}: ${errorText(response.body?.string().orEmpty())}")
                        val source = response.body?.source() ?: throw IOException("SSE 响应为空")
                        readSse(source, onEvent)
                    } catch (error: Throwable) { if (!call.isCanceled()) onError(error) }
                }
            }
        })
        return call
    }

    private fun readSse(source: BufferedSource, onEvent: (CompanionEvent) -> Unit) {
        var name = "message"
        val data = StringBuilder()
        while (!source.exhausted()) {
            val line = source.readUtf8Line() ?: break
            if (line.isEmpty()) {
                if (data.isNotEmpty()) onEvent(CompanionEvent(name, JSONObject(data.toString().trimEnd('\n'))))
                name = "message"; data.setLength(0)
            } else if (line.startsWith("event:")) name = line.substringAfter(':').trim()
            else if (line.startsWith("data:")) data.append(line.substringAfter(':').trimStart()).append('\n')
        }
    }

    private fun errorText(text: String): String = try { JSONObject(text).optString("error", text) } catch (_: Exception) { text }

}
