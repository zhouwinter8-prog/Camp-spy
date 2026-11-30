using System;
using System.IO;
using System.Collections.Generic;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.UI;
[InitializeOnLoad] public static class MatchVideoCapture {
 static double next;static RenderTexture rt;static Texture2D pixels;static Material wood;static GameObject floor;static long frame;
 static MatchVideoCapture(){EditorApplication.update+=Tick;}
 static void Tick(){
  if(File.Exists("Temp/Recording.play")&&!EditorApplication.isCompiling&&!EditorApplication.isUpdating&&!EditorApplication.isPlayingOrWillChangePlaymode){File.Delete("Temp/Recording.play");if(EditorSceneManager.GetActiveScene().isDirty){File.WriteAllText("Temp/Recording.error","Scene dirty; save before changing scenes");return;}EditorSceneManager.OpenScene("Assets/Scenes/PreconstructedTcgTable.unity");EditorApplication.isPlaying=true;return;}
  if(!EditorApplication.isPlaying||!File.Exists("Temp/MatchVideo.record")||Camera.main==null||EditorApplication.timeSinceStartup<next)return;
  next=EditorApplication.timeSinceStartup+1.0/30;
  if(rt==null){rt=new RenderTexture(960,720,24);pixels=new Texture2D(960,720,TextureFormat.RGB24,false);}
  if(wood==null){var tex=new Texture2D(2,2);tex.LoadImage(File.ReadAllBytes("../录制输出/真实木桌背景-预览.png"));wood=new Material(Shader.Find("Arena/RecordingWood"));wood.mainTexture=tex;floor=GameObject.CreatePrimitive(PrimitiveType.Plane);floor.name="Recording background only";floor.transform.position=new Vector3(0,-.7f,0);floor.transform.localScale=Vector3.one*15;floor.GetComponent<Renderer>().sharedMaterial=wood;floor.SetActive(false);}
  var camera=Camera.main;var old=camera.targetTexture;var active=RenderTexture.active;
  var mats=new Dictionary<Renderer,Material[]>();var hidden=new List<Renderer>();var colors=new Dictionary<Image,Color>();var positions=new Dictionary<RectTransform,Vector2>();var outlines=new List<Outline>();var cardMats=new List<Material>();
  try{
   floor.SetActive(true);
   foreach(var r in UnityEngine.Object.FindObjectsOfType<Renderer>()){
    if(r.enabled&&(r.name=="Table Plinth"||r.name=="Playmat"||r.name=="Opponent Half"||r.name=="Player Half")){hidden.Add(r);r.enabled=false;}
    if(r.name=="Card face"){mats[r]=r.sharedMaterials;var m=new Material(r.sharedMaterial);m.shader=Shader.Find("UI/Default");m.renderQueue=3500;r.sharedMaterial=m;cardMats.Add(m);}
   }
   foreach(var im in UnityEngine.Object.FindObjectsOfType<Image>()){if(im.color.a>.8f&&im.color.maxColorComponent<.3f){colors[im]=im.color;var c=im.color;c.a=0;im.color=c;}}
   foreach(var t in UnityEngine.Object.FindObjectsOfType<Text>()){
    if(t.transform.parent!=null&&t.transform.parent.name=="Battle text"&&(t.text=="KNOCKED OUT"||(t.text.StartsWith("-")&&t.text.EndsWith(" HP")))){var rect=t.transform.parent.GetComponent<RectTransform>();positions[rect]=rect.anchoredPosition;rect.anchoredPosition=new Vector2(185,t.text=="KNOCKED OUT"?-450:-390);}
    if(t.GetComponent<Outline>()==null){var o=t.gameObject.AddComponent<Outline>();o.effectColor=new Color(0,0,0,.95f);o.effectDistance=new Vector2(1,-1);outlines.Add(o);}}
   camera.targetTexture=rt;camera.Render();RenderTexture.active=rt;pixels.ReadPixels(new Rect(0,0,960,720),0,0);pixels.Apply();
   File.WriteAllBytes("Temp/match-video.tmp",pixels.EncodeToJPG(93));if(File.Exists("Temp/match-video.jpg"))File.Replace("Temp/match-video.tmp","Temp/match-video.jpg",null);else File.Move("Temp/match-video.tmp","Temp/match-video.jpg");
   File.AppendAllText("Temp/capture-times.jsonl","{\"frame\":"+(frame++)+",\"time\":"+DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()+"}\n");
  }catch(Exception e){File.WriteAllText("Temp/Recording.error",e.ToString());}
  finally {camera.targetTexture=old;RenderTexture.active=active;foreach(var p in positions)if(p.Key!=null)p.Key.anchoredPosition=p.Value;foreach(var r in hidden)if(r!=null)r.enabled=true;foreach(var p in mats)if(p.Key!=null)p.Key.sharedMaterials=p.Value;foreach(var p in colors)if(p.Key!=null)p.Key.color=p.Value;foreach(var o in outlines)UnityEngine.Object.DestroyImmediate(o);foreach(var m in cardMats)UnityEngine.Object.DestroyImmediate(m);floor.SetActive(false);}
 }
}
