using System;
using System.IO;
using System.Linq;
using System.Text;
using UnityEngine;
using UnityEditor;
using UnityEditor.SceneManagement;

[InitializeOnLoad]
public static class BuildModelTable
{
    const string Art="Assets/Art/PokemonModels/";
    const string Scene="Assets/Scenes/ModelTcgTable.unity";
    static readonly string[] Folders={"004_Charmander","005_Charmeleon","001_Bulbasaur","002_Ivysaur"};
    static readonly string[] Names={"Charmander","Charmeleon","Bulbasaur","Ivysaur"};
    static StringBuilder report;
    static BuildModelTable(){EditorApplication.update+=Check;}
    static void Check()
    {
        if(!File.Exists("Temp/ModelTable.request")||EditorApplication.isCompiling||EditorApplication.isUpdating||EditorApplication.isPlayingOrWillChangePlaymode)return;
        File.Delete("Temp/ModelTable.request");
        try{Build();}catch(Exception e){File.WriteAllText("Temp/ModelTable.error.txt",e.ToString());Debug.LogException(e);}
    }
    [MenuItem("IrisView/Create Model TCG Table")]
    public static void Build()
    {
        if(EditorApplication.isPlayingOrWillChangePlaymode||EditorSceneManager.GetActiveScene().isDirty)throw new InvalidOperationException("Stop Play and save scene first.");
        report=new StringBuilder();
        BuildTcgTable.Create();
        var scene=EditorSceneManager.GetActiveScene();
        var camera=Camera.main;
        camera.orthographic=false;camera.fieldOfView=43;
        camera.transform.position=new Vector3(8,17,-18);camera.transform.LookAt(new Vector3(0,0,0));
        camera.backgroundColor=new Color(.014f,.023f,.04f);
        var preview=new GameObject("TCG rules and battle").AddComponent<ModernBattlePreview>();
        preview.forms=new GameObject[4];preview.actors=new Transform[2];
        preview.effectMaterial=Material("Skill",new Color(1,.75f,.24f));
        preview.effectMaterial.shader=Shader.Find("Unlit/Color");
        for(int i=0;i<2;i++)
        {
            var actor=new GameObject(i==0?"Player active Pokemon":"Opponent active Pokemon").transform;
            actor.position=new Vector3(0,.22f,i==0?-1.82f:1.82f);
            preview.actors[i]=actor;
            for(int stage=0;stage<2;stage++)
            {
                int n=i*2+stage;
                preview.forms[n]=Model(n,actor,i==0?0:180);
                preview.forms[n].SetActive(stage==0);
            }
            Card("Active card",i==0?"me02-011":"me01-001",new Vector3(i==0?-2.3f:2.3f,.20f,i==0?-1.82f:1.82f),1.45f);
        }
        Card("Charmeleon in hand","me02-012",new Vector3(-1.1f,.22f,-6.6f),1.25f);
        Card("Charmander in hand","me02-011",new Vector3(1.1f,.22f,-6.6f),1.25f);
        Card("Ivysaur in opponent hand","me01-002",new Vector3(-1.1f,.22f,6.6f),1.25f);
        Card("Bulbasaur in opponent hand","me01-001",new Vector3(1.1f,.22f,6.6f),1.25f);
        // Preview still writes the existing rule-state file; the screen UI owns readable labels.
        preview.heading=HiddenText("Turn");preview.left=HiddenText("Fire stats");preview.right=HiddenText("Grass stats");
        preview.status=HiddenText("Result");preview.controls=HiddenText("Controls");
        var ui=new GameObject("Table interaction").AddComponent<TcgTableUI>();ui.preview=preview;
        ui.tableCards=new[]{GameObject.Find("Active card me02-011").GetComponent<Renderer>(),GameObject.Find("Active card me01-001").GetComponent<Renderer>()};
        ui.evolutionCardsInHand=new[]{GameObject.Find("Charmeleon in hand me02-012"),GameObject.Find("Ivysaur in opponent hand me01-002")};
        ui.cardFaces=new Texture2D[4];
        string[] ids={"me02-011","me02-012","me01-001","me01-002"};
        for(int i=0;i<4;i++)ui.cardFaces[i]=AssetDatabase.LoadAssetAtPath<Texture2D>("Assets/Art/CardFaces/"+ids[i]+".png");
        var key=new GameObject("Key light").AddComponent<Light>();key.type=LightType.Directional;key.intensity=1.1f;key.transform.rotation=Quaternion.Euler(45,-30,0);
        RenderSettings.ambientLight=new Color(.65f,.65f,.65f);
        EditorSceneManager.SaveScene(scene,Scene);AssetDatabase.SaveAssets();
        Capture(camera,"../IrisView-Arena-Bridge/evidence/model-tcg-table-camera.png");
        File.WriteAllText("Temp/ModelTable.report.txt",report.ToString());
        File.WriteAllText("Temp/ModelTable.result.json","{\"scene\":\""+Scene+"\",\"forms\":4,\"fullTcg\":false}");
    }
    static GameObject Model(int n,Transform actor,float yaw)
    {
        string path=Art+Folders[n]+"/"+Names[n]+".fbx";
        var asset=AssetDatabase.LoadAssetAtPath<GameObject>(path);
        if(asset==null)throw new IOException("Missing imported model: "+path);
        var wrapper=new GameObject(Names[n]);wrapper.transform.SetParent(actor,false);
        var model=(GameObject)PrefabUtility.InstantiatePrefab(asset);model.transform.SetParent(wrapper.transform,false);
        model.transform.localRotation=Quaternion.Euler(0,yaw,0);
        // Pose the imported fire skeletons out of their export T pose.
        if(n<2)
        {
            foreach(var bone in model.GetComponentsInChildren<Transform>(true))
            {
                if(bone.name!="LArm" && bone.name!="RArm")continue;
                if(bone.childCount==0)continue;
                var direction=bone.GetChild(0).position-bone.position;
                float sign=bone.name=="LArm"?1:-1;
                var target=model.transform.TransformDirection(new Vector3(sign*.4f,-.8f,.25f));
                bone.rotation=Quaternion.FromToRotation(direction,target)*bone.rotation;
            }
        }
        var renderers=model.GetComponentsInChildren<Renderer>(true);
        var bounds=new Bounds();bool first=true;
        foreach(var r in renderers){if(first){bounds=r.bounds;first=false;}else bounds.Encapsulate(r.bounds);}
        float scale=2.45f/Mathf.Max(bounds.size.y,.001f);
        wrapper.transform.localScale=Vector3.one*scale;
        model.transform.localPosition=new Vector3(actor.position.x-bounds.center.x,actor.position.y-bounds.min.y,actor.position.z-bounds.center.z);
        report.AppendLine(Names[n]+" original bounds "+bounds+" scale "+scale);
        foreach(var r in renderers)
        {
            report.AppendLine("renderer "+r.name+" materials "+string.Join(",",r.sharedMaterials.Select(m=>m==null?"null":m.name)));
            var mats=r.sharedMaterials;
            for(int j=0;j<mats.Length;j++)
            {
                string label=mats[j]==null?r.name:mats[j].name;
                var texture=FindTexture(n,label);
                var mat=Material(Names[n]+"_"+label,Color.white);
                mat.shader=Shader.Find("Standard");mat.SetFloat("_Glossiness",.1f);
                if(texture!=null && texture.name.Contains("Fire"))
                {
                    // These files are grayscale effect masks, not colour textures.
                    mat.shader=Shader.Find("Unlit/Color");mat.color=new Color(1,.34f,.025f);mat.mainTexture=null;
                }
                else if(texture!=null)mat.mainTexture=texture;
                mats[j]=mat;report.AppendLine("  "+label+" -> "+(texture==null?"NO TEXTURE":texture.name));
            }
            r.sharedMaterials=mats;
        }
        return wrapper;
    }
    static Texture2D FindTexture(int n,string label)
    {
        var textures=AssetDatabase.FindAssets("t:Texture2D",new[]{Art+Folders[n]+"/tex"}).Select(g=>AssetDatabase.LoadAssetAtPath<Texture2D>(AssetDatabase.GUIDToAssetPath(g))).ToArray();
        string key=label.ToLowerInvariant().Replace("material","");
        // The original FBX texture links were checked with scripts/inspect_fbx_materials.py.
        string mapped=null;
        if(n==0) mapped=label=="Material #34"?"pm0004_00_Eye1":label=="Material #35"?"pm0004_00_Body1":"pm0004_00_FireStenA1";
        if(n==1) mapped=label=="Material #34"?"pm0005_00_Body1":label=="Material #35"?"pm0005_00_Eye1_Merged":"pm0005_00_FireStenA1";
        if(n==2) mapped=label=="Material #10"?"pm0001_00_BodyA1":label=="Material #11"?"pm0001_00_Eye1_Merged":"pm0001_00_BodyB1";
        if(n==3) mapped=label=="Material #46"?"pm0002_00_BodyA1":label=="Material #47"?"pm0002_00_Eye1":label=="Material #48"?"pm0002_00_BodyB1":"pm0002_00_BodyC1";
        var linked=textures.FirstOrDefault(t=>t.name==mapped);if(linked!=null)return linked;
        var exact=textures.FirstOrDefault(t=>key.Contains(t.name.ToLowerInvariant())||t.name.ToLowerInvariant().Contains(key.Trim())&&key.Trim().Length>3);
        if(exact!=null)return exact;
        string token=key.Contains("eye")?"eye":key.Contains("core")?"firecorea1":key.Contains("sten")||key.Contains("flame")?"firestena1":key.Contains("bodyb")?"bodyb1":key.Contains("bodyc")?"bodyc1":"body";
        return textures.FirstOrDefault(t=>t.name.ToLowerInvariant().Contains(token));
    }
    static Material Material(string name,Color color)
    {
        const string folder="Assets/Art/ModelTable";Directory.CreateDirectory(folder);
        string path=folder+"/"+string.Concat(name.Select(c=>char.IsLetterOrDigit(c)?c:'_'))+".mat";
        var m=AssetDatabase.LoadAssetAtPath<Material>(path);
        if(m==null){m=new Material(Shader.Find("Unlit/Texture"));AssetDatabase.CreateAsset(m,path);}
        m.color=color;EditorUtility.SetDirty(m);return m;
    }
    static TextMesh HiddenText(string name){var t=new GameObject(name).AddComponent<TextMesh>();t.GetComponent<Renderer>().enabled=false;return t;}
    static void Card(string name,string id,Vector3 position,float width)
    {
        var q=GameObject.CreatePrimitive(PrimitiveType.Quad);q.name=name+" "+id;
        q.transform.position=position;q.transform.rotation=Quaternion.Euler(90,0,0);q.transform.localScale=new Vector3(width,width*1.4f,1);
        var mat=Material(id,Color.white);mat.mainTexture=AssetDatabase.LoadAssetAtPath<Texture2D>("Assets/Art/CardFaces/"+id+".png");q.GetComponent<Renderer>().sharedMaterial=mat;
        UnityEngine.Object.DestroyImmediate(q.GetComponent<Collider>());
    }
    static void Capture(Camera c,string relative)
    {
        string path=Path.GetFullPath(relative);Directory.CreateDirectory(Path.GetDirectoryName(path));
        var rt=new RenderTexture(1200,900,24);var old=c.targetTexture;var active=RenderTexture.active;
        var tex=new Texture2D(1200,900,TextureFormat.RGB24,false);
        try{c.targetTexture=rt;c.Render();RenderTexture.active=rt;tex.ReadPixels(new Rect(0,0,1200,900),0,0);tex.Apply();File.WriteAllBytes(path,tex.EncodeToPNG());}
        finally{c.targetTexture=old;RenderTexture.active=active;UnityEngine.Object.DestroyImmediate(rt);UnityEngine.Object.DestroyImmediate(tex);}
    }
}
