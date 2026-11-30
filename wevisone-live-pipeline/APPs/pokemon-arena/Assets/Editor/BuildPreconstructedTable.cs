using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

[InitializeOnLoad] public static class BuildPreconstructedTable
{
    static BuildPreconstructedTable(){EditorApplication.update+=Check;}
    static void Check(){if(!File.Exists("Temp/Preconstructed.request")||EditorApplication.isCompiling||EditorApplication.isUpdating||EditorApplication.isPlayingOrWillChangePlaymode)return;File.Delete("Temp/Preconstructed.request");try{Build();}catch(Exception e){File.WriteAllText("Temp/Preconstructed.error",e.ToString());}}
    [MenuItem("IrisView/Create Preconstructed Deck Table")]
    public static void Build()
    {
        BuildTcgTable.Create();
        var runtime=new GameObject("Preconstructed deck setup").AddComponent<PreconstructedTable>();
        string[] files=Directory.GetFiles("Assets/Art/DeckModels","*.glb").OrderBy(x=>x).ToArray();
        runtime.species=files.Select(f=>Path.GetFileNameWithoutExtension(f).Substring(5)).ToArray();
        runtime.models=files.Select(f=>AssetDatabase.LoadAssetAtPath<GameObject>(f.Replace('\\','/'))).ToArray();
        for(int i=0;i<files.Length;i++)if(runtime.models[i]==null)throw new Exception("Model import missing: "+files[i]);
        runtime.activeSlots=new Transform[2];runtime.benchSlots=new Transform[10];
        for(int side=0;side<2;side++){
            int sign=side==0?-1:1;
            var slot=new GameObject("Active "+side).transform;slot.position=new Vector3(0,.22f,sign*1.82f);runtime.activeSlots[side]=slot;
            for(int n=0;n<5;n++){slot=new GameObject("Bench "+side+" "+n).transform;slot.position=new Vector3((n-2)*1.95f,.22f,sign*4.65f);runtime.benchSlots[side*5+n]=slot;}
        }
        var cam=Camera.main;cam.orthographic=false;cam.fieldOfView=43;cam.transform.position=new Vector3(6,19,-21);cam.transform.LookAt(Vector3.zero);
        var light=new GameObject("Key light").AddComponent<Light>();light.type=LightType.Directional;light.intensity=1.1f;light.transform.rotation=Quaternion.Euler(50,-30,0);RenderSettings.ambientLight=new Color(.65f,.65f,.65f);
        EditorSceneManager.SaveScene(EditorSceneManager.GetActiveScene(),"Assets/Scenes/PreconstructedTcgTable.unity");
        File.WriteAllText("Temp/Preconstructed.result","Imported "+files.Length+" models; two 60-card deck manifests; complete finite-pool match via CelebrationMatchView.");
        EditorApplication.isPlaying=true;
    }
}
