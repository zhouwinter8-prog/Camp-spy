import Foundation

public struct CompanionEvent: Sendable {
    public let name: String
    public let data: Data

    public var json: [String: Any] { (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] ?? [:] }
    public var type: String { json["type"] as? String ?? name }
}

public struct ConversationMessage: Encodable, Sendable {
    public let conversation: String
    public let message: String
    public var mode = "listen"
    public var activity = "companion"
    public var agent = "companion"

    public init(conversation: String, message: String) {
        self.conversation = conversation
        self.message = message
    }
}

public struct VoiceTranscript: Decodable, Sendable {
    public let text: String
    public let duration: Double?
    public let language: String?
    public let emotion: VoiceEmotion?
    public let local: Bool?
}

public struct VoiceEmotion: Decodable, Sendable {
    public let source: String
    public let labels: [String]
    public let events: [String]
    public let uncertain: Bool
}

public enum CompanionClientError: Error {
    case invalidBaseURL
    case invalidResponse
    case http(Int, String)
}

/// Native iOS transport for the single-user Companion API.
public final class CompanionClient: @unchecked Sendable {
    private let apiBase: URL
    private let session: URLSession

    public init(apiBaseURL: URL, session: URLSession = .shared) throws {
        guard apiBaseURL.path.trimmingCharacters(in: CharacterSet(charactersIn: "/")).hasSuffix("api/v1"),
              apiBaseURL.scheme == "https" || apiBaseURL.host == "127.0.0.1" || apiBaseURL.host == "localhost" else {
            throw CompanionClientError.invalidBaseURL
        }
        self.apiBase = URL(string: apiBaseURL.absoluteString.hasSuffix("/") ? apiBaseURL.absoluteString : apiBaseURL.absoluteString + "/")!
        self.session = session
    }

    private func url(_ path: String) -> URL { URL(string: path, relativeTo: apiBase)!.absoluteURL }

    public func capabilities() async throws -> Data { try await get("capabilities") }
    public func voiceStatus() async throws -> Data { try await get("voice/status") }
    public func callStatus() async throws -> Data { try await get("call/status") }
    public func history(conversation: String) async throws -> Data {
        try await post("history", body: JSONEncoder().encode(["conversation": conversation]))
    }
    public func clearHistory(conversation: String) async throws -> Data {
        try await send("DELETE", path: "history", body: JSONEncoder().encode(["conversation": conversation]))
    }

    public func transcribe(audio: Data, mimeType: String = "audio/wav") async throws -> VoiceTranscript {
        var request = URLRequest(url: url("voice/transcribe"))
        request.httpMethod = "POST"
        request.setValue(mimeType, forHTTPHeaderField: "Content-Type")
        request.httpBody = audio
        let data = try await perform(request)
        return try JSONDecoder().decode(VoiceTranscript.self, from: data)
    }

    public func chat(_ message: ConversationMessage) -> AsyncThrowingStream<CompanionEvent, Error> {
        stream(path: "chat", body: (try? JSONEncoder().encode(message)) ?? Data())
    }

    public func synthesize(text: String, style: String = "gentle", expression: String = "soft") -> AsyncThrowingStream<CompanionEvent, Error> {
        let payload: [String: String] = ["text": text, "style": style, "expression": expression]
        return stream(path: "tts", body: (try? JSONEncoder().encode(payload)) ?? Data())
    }

    public func makeRealtimeWebSocket() -> URLSessionWebSocketTask {
        var components = URLComponents(url: url("call/live"), resolvingAgainstBaseURL: false)!
        components.scheme = components.scheme == "https" ? "wss" : "ws"
        let task = session.webSocketTask(with: components.url!)
        task.resume()
        return task
    }

    public func sendRealtimeAudio(_ pcm16Frame: Data, on socket: URLSessionWebSocketTask) async throws {
        guard pcm16Frame.count == 1024 else { throw CompanionClientError.invalidResponse }
        try await socket.send(.data(pcm16Frame))
    }

    public func sendControl(_ message: [String: Any], on socket: URLSessionWebSocketTask) async throws {
        let data = try JSONSerialization.data(withJSONObject: message)
        try await socket.send(.string(String(decoding: data, as: UTF8.self)))
    }

    private func get(_ path: String) async throws -> Data {
        var request = URLRequest(url: url(path)); request.httpMethod = "GET"
        return try await perform(request)
    }
    private func post(_ path: String, body: Data) async throws -> Data { try await send("POST", path: path, body: body) }
    private func send(_ method: String, path: String, body: Data) async throws -> Data {
        var request = URLRequest(url: url(path)); request.httpMethod = method
        request.setValue("application/json", forHTTPHeaderField: "Content-Type"); request.httpBody = body
        return try await perform(request)
    }
    private func perform(_ request: URLRequest) async throws -> Data {
        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse else { throw CompanionClientError.invalidResponse }
        guard (200..<300).contains(http.statusCode) else {
            let body = (try? JSONSerialization.jsonObject(with: data)) as? [String: String]
            throw CompanionClientError.http(http.statusCode, body?["error"] ?? String(decoding: data, as: UTF8.self))
        }
        return data
    }

    private func stream(path: String, body: Data) -> AsyncThrowingStream<CompanionEvent, Error> {
        AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    var request = URLRequest(url: url(path)); request.httpMethod = "POST"
                    request.setValue("application/json", forHTTPHeaderField: "Content-Type")
                    request.setValue("text/event-stream", forHTTPHeaderField: "Accept")
                    request.httpBody = body
                    let (bytes, response) = try await session.bytes(for: request)
                    guard let http = response as? HTTPURLResponse else { throw CompanionClientError.invalidResponse }
                    guard (200..<300).contains(http.statusCode) else { throw CompanionClientError.http(http.statusCode, "请求失败") }
                    var name = "message"
                    var data = ""
                    for try await line in bytes.lines {
                        if line.isEmpty {
                            if !data.isEmpty { continuation.yield(CompanionEvent(name: name, data: Data(data.trimmingCharacters(in: .newlines).utf8))) }
                            name = "message"; data = ""
                        } else if line.hasPrefix("event:") { name = String(line.dropFirst(6)).trimmingCharacters(in: .whitespaces) }
                        else if line.hasPrefix("data:") { data += String(line.dropFirst(5)).trimmingCharacters(in: .whitespaces) + "\n" }
                    }
                    if !data.isEmpty { continuation.yield(CompanionEvent(name: name, data: Data(data.trimmingCharacters(in: .newlines).utf8))) }
                    continuation.finish()
                } catch { continuation.finish(throwing: error) }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }
}
