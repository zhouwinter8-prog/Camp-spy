using UnityEngine;
using UnityEditor;
using UnityEditor.SceneManagement;
using System;
using System.IO;

[InitializeOnLoad]
public static class BuildModernBattle
{
    const string Dir="Assets/Art/ModernWhitebox";
    static Material clay, detail, dark, light, ground;
    static Mesh cone;
    static BuildModernBattle() { EditorApplication.update+=Check; }
    static void Check()
    {
        if(!File.Exists("Temp/ModernBattleBuild.request") || EditorApplication.isCompiling || EditorApplication.isUpdating || EditorApplication.isPlayingOrWillChangePlaymode) return;
        File.Delete("Temp/ModernBattleBuild.request");
        try { Build(); }
        catch(Exception e) { File.WriteAllText("Temp/ModernBattleBuild.error.txt",e.ToString()); Debug.LogException(e); }
    }
    [MenuItem("IrisView/Create Modern Whitebox Battle")]
    public static void Build()
    {
        if(EditorApplication.isPlayingOrWillChangePlaymode || EditorSceneManager.GetActiveScene().isDirty)
            throw new InvalidOperationException("Stop Play and save the current scene first.");
        VerifyRules();
        Directory.CreateDirectory(Dir);Directory.CreateDirectory("Assets/Scenes");AssetDatabase.Refresh();
        clay=Mat("Porcelain",new Color(.88f,.89f,.91f));detail=Mat("ClayDetail",new Color(.59f,.63f,.69f));
        dark=Mat("Eyes",new Color(.025f,.035f,.05f));light=Mat("SkillLight",Color.white,true);
        ground=Mat("Stage",new Color(.055f,.068f,.09f));
        cone=AssetDatabase.LoadAssetAtPath<Mesh>(Dir+"/Point.mesh");
        if(cone==null) { cone=MakeCone();AssetDatabase.CreateAsset(cone,Dir+"/Point.mesh"); }
        var scene=EditorSceneManager.NewScene(NewSceneSetup.EmptyScene,NewSceneMode.Single);
        var p=new GameObject("Modern TCG Whitebox").AddComponent<ModernBattlePreview>();
        p.forms=new GameObject[4];p.actors=new Transform[2];p.effectMaterial=light;
        for(int side=0;side<2;side++)
        {
            var actor=new GameObject(side==0?"Fire evolution line":"Grass evolution line");
            actor.transform.position=new Vector3(side==0?-2.1f:2.1f,.18f,0);p.actors[side]=actor.transform;
            for(int stage=0;stage<2;stage++)
            {
                string name=side==0?(stage==0?"Charmander":"Charmeleon"):(stage==0?"Bulbasaur":"Ivysaur");
                var model=new GameObject(name+" Whitebox");
                if(side==0) FireModel(model.transform,stage==1);else GrassModel(model.transform,stage==1);
                PrefabUtility.SaveAsPrefabAsset(model,Dir+"/"+name+".prefab");
                model.transform.SetParent(actor.transform,false);p.forms[side*2+stage]=model;model.SetActive(stage==0);
            }
            Part(null,"Display plinth",PrimitiveType.Cylinder,new Vector3(side==0?-2.1f:2.1f,-.02f,0),new Vector3(3.1f,.16f,2.7f),detail);
        }
        Part(null,"Table",PrimitiveType.Cube,new Vector3(0,-.40f,0),new Vector3(11,.55f,7),ground);
        Part(null,"Studio floor",PrimitiveType.Cube,new Vector3(0,-.75f,0),new Vector3(60,.1f,60),ground);
        var camera=new GameObject("Main Camera").AddComponent<Camera>();camera.tag="MainCamera";
        camera.transform.position=new Vector3(0,4.5f,-10.8f);camera.transform.LookAt(new Vector3(0,1.25f,0));
        camera.fieldOfView=39;camera.nearClipPlane=.1f;camera.farClipPlane=100;
        camera.clearFlags=CameraClearFlags.SolidColor;camera.backgroundColor=new Color(.012f,.018f,.028f);
        p.heading=Hud(camera,"Heading",new Vector3(0,2.12f,7),TextAnchor.MiddleCenter,.15f);
        p.left=Hud(camera,"Left stats",new Vector3(-3.04f,1.65f,7),TextAnchor.UpperLeft,.105f);
        p.right=Hud(camera,"Right stats",new Vector3(.35f,1.65f,7),TextAnchor.UpperLeft,.105f);
        p.status=Hud(camera,"Action result",new Vector3(0,-1.56f,7),TextAnchor.UpperCenter,.12f);
        p.controls=Hud(camera,"Controls",new Vector3(0,-2.10f,7),TextAnchor.UpperCenter,.095f);
        p.heading.text="MODERN TCG / WHITEBOX";p.left.text="CHARMANDER / I / 80 HP";p.right.text="BULBASAUR / I / 80 HP";
        p.status.text="REALTIME 3D / CONTROLLED RULES SLICE";p.controls.text="SPACE DEMO / A ATTACK / E EVOLVE / N PASS / R RESET";
        LightSource("Key",new Vector3(40,-25,0),1.2f);LightSource("Rim",new Vector3(30,140,0),.85f);
        RenderSettings.ambientLight=new Color(.35f,.38f,.43f);RenderSettings.fog=false;
        EditorSceneManager.SaveScene(scene,"Assets/Scenes/ModernWhiteboxBattle.unity");AssetDatabase.SaveAssets();
        File.WriteAllText("Temp/ModernBattleBuild.result.json","{\"scene\":\"Assets/Scenes/ModernWhiteboxBattle.unity\",\"prefabs\":4,\"rulesChecks\":11,\"fullTcg\":false}");
        Debug.Log("MODERN_WHITEBOX_READY: four forms; eleven rule checks passed.");
    }
    static void FireModel(Transform root,bool evolved)
    {
        float size=evolved?1.12f:1;
        var body=Part(root,"Torso",PrimitiveType.Sphere,new Vector3(0,1.03f,.05f),new Vector3(.95f,1.4f,.80f),clay);
        Part(root,"Belly",PrimitiveType.Sphere,new Vector3(0,1.02f,-.31f),new Vector3(.63f,.96f,.15f),detail);
        Part(root,"Head",PrimitiveType.Sphere,new Vector3(0,1.97f,-.1f),new Vector3(1.05f,.91f,.84f),clay);
        Part(root,"Muzzle",PrimitiveType.Sphere,new Vector3(0,1.77f,-.46f),new Vector3(.72f,.35f,.38f),clay);
        for(int s=-1;s<=1;s+=2)
        {
            Part(root,"Eye",PrimitiveType.Sphere,new Vector3(s*.29f,2.04f,-.458f),new Vector3(.16f,.27f,.065f),dark);
            Part(root,"Eye glint",PrimitiveType.Sphere,new Vector3(s*.30f,2.10f,-.495f),Vector3.one*.045f,clay);
            var arm=Part(root,"Arm",PrimitiveType.Capsule,new Vector3(s*.58f,1.10f,-.12f),new Vector3(.25f,.42f,.27f),clay);
            arm.transform.localRotation=Quaternion.Euler(10,0,s*38);
            Part(root,"Haunch",PrimitiveType.Sphere,new Vector3(s*.38f,.40f,.03f),new Vector3(.49f,.65f,.52f),clay);
            Part(root,"Foot",PrimitiveType.Sphere,new Vector3(s*.39f,.15f,-.24f),new Vector3(.48f,.26f,.63f),clay);
            for(int toe=-1;toe<=1;toe++) Point(root,"Claw",new Vector3(s*.39f+toe*.12f,.17f,-.53f),new Vector3(.075f,.19f,.075f),new Vector3(-90,0,0),detail);
            if(evolved) Point(root,"Brow",new Vector3(s*.26f,2.20f,-.46f),new Vector3(.27f,.14f,.13f),new Vector3(0,0,s*60),detail);
        }
        for(int i=0;i<5;i++) Part(root,"Tail segment",PrimitiveType.Sphere,new Vector3(.12f+i*.15f,.46f+i*.105f,.38f+i*.22f),Vector3.one*(.37f-i*.045f),clay);
        Point(root,"Tail flame outer",new Vector3(.76f,1.03f,1.35f),new Vector3(.42f,.75f,.30f),Vector3.zero,clay);
        Point(root,"Tail flame core",new Vector3(.76f,1.03f,1.18f),new Vector3(.22f,.42f,.15f),Vector3.zero,detail);
        if(evolved) Point(root,"Head horn",new Vector3(0,2.31f,.18f),new Vector3(.43f,.52f,.40f),new Vector3(25,0,0),clay);
        root.localScale=Vector3.one*size;
    }
    static void GrassModel(Transform root,bool evolved)
    {
        Part(root,"Body",PrimitiveType.Sphere,new Vector3(0,.71f,.15f),new Vector3(1.24f,.88f,1.49f),clay);
        Part(root,"Head",PrimitiveType.Sphere,new Vector3(0,.88f,-.63f),new Vector3(1.42f,.96f,1.02f),clay);
        Part(root,"Muzzle",PrimitiveType.Sphere,new Vector3(0,.66f,-1.03f),new Vector3(1.13f,.40f,.37f),clay);
        for(int s=-1;s<=1;s+=2)
        {
            Point(root,"Ear",new Vector3(s*.49f,1.19f,-.47f),new Vector3(.42f,.52f,.37f),new Vector3(0,0,-s*20),clay);
            Part(root,"Eye",PrimitiveType.Sphere,new Vector3(s*.43f,1.00f,-1.04f),new Vector3(.24f,.32f,.065f),dark);
            Part(root,"Eye glint",PrimitiveType.Sphere,new Vector3(s*.44f,1.08f,-1.08f),Vector3.one*.058f,clay);
            for(int z=-1;z<=1;z+=2)
            {
                Part(root,"Leg",PrimitiveType.Capsule,new Vector3(s*.45f,.29f,z*.50f),new Vector3(.43f,.31f,.49f),clay);
                for(int toe=-1;toe<=1;toe++) Part(root,"Toe",PrimitiveType.Sphere,new Vector3(s*.45f+toe*.10f,.10f,z*.50f-.22f),new Vector3(.09f,.09f,.14f),detail);
            }
            Part(root,"Skin marking",PrimitiveType.Sphere,new Vector3(s*.58f,.87f,-.05f),new Vector3(.045f,.20f,.27f),detail);
        }
        if(!evolved)
        {
            Part(root,"Seed bulb",PrimitiveType.Sphere,new Vector3(0,1.40f,.43f),new Vector3(1.05f,1.12f,1.05f),detail);
            for(int i=0;i<6;i++)
            {
                float a=i*Mathf.PI/3;Point(root,"Bulb seam",new Vector3(Mathf.Cos(a)*.32f,1.42f,.43f+Mathf.Sin(a)*.32f),new Vector3(.25f,.78f,.24f),new Vector3(0,-i*60,15),clay);
            }
        }
        else
        {
            for(int i=0;i<6;i++)
            {
                float a=i*Mathf.PI/3;
                var leaf=Part(root,"Leaf",PrimitiveType.Sphere,new Vector3(Mathf.Cos(a)*.57f,1.36f,.40f+Mathf.Sin(a)*.57f),new Vector3(.45f,.11f,1.13f),detail);
                leaf.transform.localRotation=Quaternion.Euler(15,-i*60+90,0);
            }
            Part(root,"Flower bud",PrimitiveType.Sphere,new Vector3(0,1.91f,.40f),new Vector3(.92f,1.07f,.87f),clay);
            Point(root,"Bud tip",new Vector3(0,2.24f,.40f),new Vector3(.66f,.45f,.60f),Vector3.zero,clay);
            root.localScale=Vector3.one*1.08f;
        }
    }
    static GameObject Part(Transform parent,string name,PrimitiveType type,Vector3 pos,Vector3 scale,Material mat)
    {
        var go=GameObject.CreatePrimitive(type);go.name=name;go.transform.SetParent(parent,false);
        go.transform.localPosition=pos;go.transform.localScale=scale;go.GetComponent<Renderer>().sharedMaterial=mat;
        UnityEngine.Object.DestroyImmediate(go.GetComponent<Collider>());return go;
    }
    static void Point(Transform parent,string name,Vector3 pos,Vector3 scale,Vector3 rot,Material mat)
    {
        var go=new GameObject(name);go.transform.SetParent(parent,false);go.transform.localPosition=pos;go.transform.localScale=scale;
        go.transform.localEulerAngles=rot;go.AddComponent<MeshFilter>().sharedMesh=cone;go.AddComponent<MeshRenderer>().sharedMaterial=mat;
    }
    static Mesh MakeCone()
    {
        const int n=12;var v=new Vector3[n+2];var t=new int[n*6];v[0]=Vector3.up*.5f;v[n+1]=Vector3.down*.5f;
        for(int i=0;i<n;i++)v[i+1]=new Vector3(Mathf.Cos(i*2*Mathf.PI/n)*.5f,-.5f,Mathf.Sin(i*2*Mathf.PI/n)*.5f);
        for(int i=0;i<n;i++){int j=(i+1)%n;t[i*6]=0;t[i*6+1]=j+1;t[i*6+2]=i+1;t[i*6+3]=n+1;t[i*6+4]=i+1;t[i*6+5]=j+1;}
        var mesh=new Mesh();mesh.name="Whitebox point";mesh.vertices=v;mesh.triangles=t;mesh.RecalculateNormals();return mesh;
    }
    static Material Mat(string name,Color color,bool unlit=false)
    {
        string path=Dir+"/"+name+".mat";var m=AssetDatabase.LoadAssetAtPath<Material>(path);
        if(m==null){m=new Material(Shader.Find(unlit?"Unlit/Color":"Standard"));AssetDatabase.CreateAsset(m,path);}
        m.color=color;if(!unlit){m.SetFloat("_Glossiness",.26f);m.SetFloat("_Metallic",0);}EditorUtility.SetDirty(m);return m;
    }
    static TextMesh Hud(Camera cam,string name,Vector3 pos,TextAnchor anchor,float size)
    {
        var go=new GameObject(name);go.transform.SetParent(cam.transform,false);go.transform.localPosition=pos*.4f;
        var text=go.AddComponent<TextMesh>();text.fontSize=64;text.characterSize=size*.08f;text.anchor=anchor;
        text.alignment=(anchor==TextAnchor.UpperLeft)?TextAlignment.Left:TextAlignment.Center;text.color=Color.white;return text;
    }
    static void LightSource(string name,Vector3 euler,float intensity)
    {
        var l=new GameObject(name).AddComponent<Light>();l.type=LightType.Directional;l.transform.eulerAngles=euler;l.intensity=intensity;l.shadows=LightShadows.Soft;
    }
    static void Require(bool ok,string message){if(!ok)throw new Exception("Rules check failed: "+message);}
    static void VerifyRules()
    {
        var b=new ModernCardBattle();b.fighters[0].energy=0;Require(!b.Attack()&&b.fighters[1].damage==0&&b.active==0,"reject insufficient energy atomically");
        Require(b.fighters[0].RetreatCost==0,"Agile zero energy");
        b.fighters[0].energy=2;Require(b.Attack()&&b.fighters[1].damage==40&&b.active==1,"Live Coal weakness");
        Require(b.Attack()&&b.fighters[0].damage==10&&b.fighters[0].retreatLocked,"Bind Down");
        Require(b.Evolve()&&b.fighters[0].Hp==100&&b.fighters[0].energy==2&&!b.fighters[0].retreatLocked,"evolution retains counters/energy and clears effects");
        Require(!b.Evolve(),"repeat evolution rejected");b.Pass();
        Require(b.Evolve()&&b.fighters[1].Hp==70,"Ivysaur damage retained");
        Require(b.Attack()&&b.fighters[0].Hp==40,"Razor Leaf");
        Require(b.Attack()&&b.Finished&&!b.Attack(),"knockout blocks further attack");
        // Additional evolution guard checks, included in the report below.
        var c=new ModernCardBattle();c.fighters[0].ownTurn=1;Require(!c.Evolve(),"first turn evolution rejected");
        c.fighters[0].ownTurn=2;c.fighters[0].enteredTurn=2;Require(!c.Evolve(),"same turn placement rejected");
        File.WriteAllText("Temp/ModernRulesChecks.txt","11 checks passed: energy; Agile; weakness; Bind Down; retained damage/energy; repeat evolution; Ivysaur HP; Razor Leaf; knockout; first turn; same-turn placement.\nControlled board only: no deck, prizes, retreat action or complete turn engine.");
    }
}
