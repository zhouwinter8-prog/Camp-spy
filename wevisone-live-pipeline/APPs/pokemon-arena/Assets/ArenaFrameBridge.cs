using UnityEngine;
using System;
using System.Collections;
using System.IO;

// Render the actual scene camera; no desktop/window capture is involved.
public class ArenaFrameBridge : MonoBehaviour
{
    RenderTexture rt;
    Texture2D pixels;
    byte[] previous;
    string currentFile;
    static bool Same(byte[] a, byte[] b){if(a==null||a.Length!=b.Length)return false;for(int i=0;i<a.Length;i++)if(a[i]!=b[i])return false;return true;}
    void OnDestroy(){if(rt!=null){rt.Release();Destroy(rt);}if(pixels!=null)Destroy(pixels);}
    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    static void Install()
    {
        if (Camera.main != null && FindObjectOfType<ArenaFrameBridge>() == null)
            new GameObject("IrisView Live Frame Bridge").AddComponent<ArenaFrameBridge>();
    }

    IEnumerator Start()
    {
        Application.runInBackground = true;
        string folder = Path.GetFullPath(Path.Combine(Application.dataPath, "../../IrisView-Arena-Bridge/bridge"));
        Directory.CreateDirectory(folder);
        // Keep the decoded frame below the simulator's resource admission limit.
        // Three in-flight A8 textures must fit the original SDK's 512 KiB pool.
        const int width = 448, height = 336;
        rt = new RenderTexture(width, height, 24);
        pixels = new Texture2D(width, height, TextureFormat.RGB24, false);
        long seq = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
        while (true)
        {
            yield return null;
            var camera = Camera.main;
            if (camera == null) { yield return new WaitForSecondsRealtime(.2f); continue; }
            var oldTarget = camera.targetTexture;
            var oldActive = RenderTexture.active;
            try
            {
                camera.targetTexture = rt;
                camera.Render();
                RenderTexture.active = rt;
                pixels.ReadPixels(new Rect(0, 0, width, height), 0, 0);
                pixels.Apply();
                ++seq;
                byte[] encoded=pixels.EncodeToPNG();
                // Static frames still publish a heartbeat, but reuse their texture.
                // Sending identical pixels under new names fills the remote image queue.
                if(!Same(previous,encoded)){
                    currentFile="frame-"+seq+".png";
                    File.WriteAllBytes(Path.Combine(folder,currentFile),encoded);
                    previous=encoded;
                }
                string name=currentFile;
                string metadata = "{\"seq\":" + seq + ",\"file\":\"" + name + "\",\"time\":" +
                    (DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() / 1000.0).ToString("F3", System.Globalization.CultureInfo.InvariantCulture) +
                    ",\"width\":" + width + ",\"height\":" + height + ",\"source\":\"Tuanjie Camera.main\"}";
                string temp = Path.Combine(folder, "latest.tmp");
                string latest = Path.Combine(folder, "latest.json");
                File.WriteAllText(temp, metadata);
                // WSL can briefly hold the metadata file open. Skip that frame
                // instead of terminating the live stream on a sharing violation.
                try
                {
                    if (File.Exists(latest)) File.Replace(temp, latest, null); else File.Move(temp, latest);
                }
                catch (IOException) { }
                if (seq % 20 == 0)
                    foreach (var file in Directory.GetFiles(folder, "frame-*.png"))
                        if (Path.GetFileName(file)!=currentFile && (DateTime.UtcNow - File.GetLastWriteTimeUtc(file)).TotalSeconds > 12)
                            try { File.Delete(file); } catch (IOException) { }
            }
            finally { camera.targetTexture = oldTarget; RenderTexture.active = oldActive; }
            yield return new WaitForSecondsRealtime(.06f);
        }
    }
}
