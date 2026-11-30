using System.IO;
using UnityEditor;
using UnityEngine;

// Explicit editor-only visual check. Does not execute card actions or change rules.
[InitializeOnLoad]
public static class MoveEffectPreview {
 static readonly string[] Moves={"V-Flame","Electrobullet","Energized Storm","Solar Beatdown","Lunatic Claw","Dark Feather","Call for Family","Tackle"};
 static int index=-1;static double next;static GameObject effect;
 static MoveEffectPreview(){EditorApplication.update+=Update;}
 [MenuItem("Tools/Pokemon Arena/Capture move palette (Play mode)")]
 static void Begin(){if(!EditorApplication.isPlaying)return;index=0;next=0;}
 static void Update(){
  if(!EditorApplication.isPlaying){index=-1;return;}
  if(File.Exists("Temp/MoveEffects.preview")){File.Delete("Temp/MoveEffects.preview");Begin();}
  if(index<0||Camera.main==null||EditorApplication.timeSinceStartup<next)return;
  var match=Object.FindObjectOfType<CelebrationMatchView>();if(match==null||match.table==null)return;
  if(effect==null){effect=new GameObject("Editor move palette preview");effect.AddComponent<CardMoveEffects>().Play(Moves[index],match.table.activeSlots[0].position,match.table.activeSlots[1].position,null);next=EditorApplication.timeSinceStartup+.65;return;}
  var camera=Camera.main;var old=camera.targetTexture;var active=RenderTexture.active;var rt=new RenderTexture(1280,960,24);var pixels=new Texture2D(1280,960,TextureFormat.RGB24,false);
  try{camera.targetTexture=rt;camera.Render();RenderTexture.active=rt;pixels.ReadPixels(new Rect(0,0,1280,960),0,0);pixels.Apply();var folder=Path.GetFullPath(Path.Combine(Application.dataPath,"../../IrisView-Arena-Bridge/evidence/move-palette"));Directory.CreateDirectory(folder);File.WriteAllBytes(Path.Combine(folder,Moves[index].Replace(" ","-")+".png"),pixels.EncodeToPNG());}
  finally{camera.targetTexture=old;RenderTexture.active=active;rt.Release();Object.DestroyImmediate(rt);Object.DestroyImmediate(pixels);Object.Destroy(effect);effect=null;}
  index++;if(index>=Moves.Length)index=-1;next=EditorApplication.timeSinceStartup+.2;
 }
}
