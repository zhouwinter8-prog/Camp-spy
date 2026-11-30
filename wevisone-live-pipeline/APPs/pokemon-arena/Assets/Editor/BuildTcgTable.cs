using System;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

// Separate from the earlier Arena demo so the original scene stays recoverable.
[InitializeOnLoad]
public static class BuildTcgTable
{
    const string ScenePath = "Assets/TcgTable.unity";
    static readonly string Request = Path.GetFullPath("Temp/TcgTableBuild.request");
    static Transform root;
    static Material ink, rim, field, cardBack, bright, muted, accent;

    static BuildTcgTable() { EditorApplication.update += CheckRequest; }

    static void CheckRequest()
    {
        if (!File.Exists(Request) || EditorApplication.isCompiling ||
            EditorApplication.isPlayingOrWillChangePlaymode || EditorApplication.isUpdating) return;
        File.Delete(Request);
        try { Create(); }
        catch (Exception e) { Debug.LogException(e); }
    }

    [MenuItem("IrisView/Create Pokemon TCG Table")]
    public static void Create()
    {
        if (EditorApplication.isPlayingOrWillChangePlaymode)
            throw new InvalidOperationException("Stop Play mode before building the TCG table.");
        var current = EditorSceneManager.GetActiveScene();
        if (current.isDirty)
            throw new InvalidOperationException("Save the current scene before creating the TCG table.");
        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
        root = new GameObject("Pokemon TCG Table").transform;
        ink = Mat("TCG Ink", new Color(.014f,.023f,.032f));
        rim = Mat("TCG Rim", new Color(.045f,.065f,.083f));
        field = Mat("TCG Field", new Color(.030f,.045f,.056f));
        cardBack = Mat("TCG Card Back", new Color(.12f,.19f,.24f));
        bright = Mat("TCG Text", new Color(.86f,.91f,.94f));
        muted = Mat("TCG Muted", new Color(.50f,.58f,.62f));
        accent = Mat("TCG Active", new Color(.52f,.80f,.86f));

        Box("Table Plinth",0,-.35f,0,20,.55f,14.8f,rim);
        Box("Playmat",0,-.045f,0,19.6f,.12f,14.4f,ink);
        Box("Opponent Half",0,.025f,3.2f,19.25f,.025f,5.95f,field);
        Box("Player Half",0,.025f,-3.2f,19.25f,.025f,5.95f,field);
        Box("Center Divider",0,.06f,0,18.8f,.025f,.025f,muted);

        Label("Game Title","POKEMON TCG",0,7.0f,9f,.48f,bright);
        Label("Table Mode","60-CARD TABLE / SETUP",0,-7.0f,11f,.38f,muted);
        BuildSide("Opponent",1);
        BuildSide("Player",-1);

        Outline("Stadium",-3.15f,0,1.45f,1.95f,muted);
        Label("Stadium Label","STADIUM",-3.15f,-1.25f,2.7f,.42f,bright);
        Label("Opponent Active Label","ACTIVE",0,3.18f,2.8f,.44f,bright);
        Label("Player Active Label","ACTIVE",0,-3.18f,2.8f,.44f,bright);

        RenderSettings.fog = false;
        RenderSettings.ambientLight = Color.white;
        var cameraGo = new GameObject("Main Camera");
        var camera = cameraGo.AddComponent<Camera>();
        camera.tag = "MainCamera";
        camera.clearFlags = CameraClearFlags.SolidColor;
        camera.backgroundColor = new Color(.009f,.015f,.021f);
        camera.orthographic = true;
        camera.orthographicSize = 7.85f;
        camera.nearClipPlane = .1f;
        camera.farClipPlane = 60f;
        cameraGo.transform.position = new Vector3(0,22,-3.0f);
        cameraGo.transform.LookAt(new Vector3(0,0,0));
        if (!EditorSceneManager.SaveScene(scene,ScenePath))
            throw new IOException("Unable to save TCG table scene.");
        AssetDatabase.SaveAssets();
        File.WriteAllText("Temp/TcgTableBuild.result.json",
            "{\"scene\":\"Assets/TcgTable.unity\",\"benchPerPlayer\":5,\"prizesPerPlayer\":6,\"rulesEngine\":false}");
        Debug.Log("TCG_TABLE_READY: "+ScenePath+"; 1 Active, 5 Bench, 6 Prize zones per player. Layout only.");
    }

    static void BuildSide(string owner,int side)
    {
        // Layout slots, not a fabricated deck or a simulated legal game state.
        float benchZ=side*4.65f;
        for(int i=0;i<5;i++)
        {
            float x=(i-2)*1.95f;
            Outline(owner+" Bench "+(i+1),x,benchZ,1.5f,1.92f,muted);
            Label(owner+" Bench Number "+(i+1),(i+1).ToString(),x,benchZ,.5f,.31f,muted);
        }
        Label(owner+" Bench Label","BENCH / 5",0,side*5.95f,9f,.42f,bright);
        Outline(owner+" Active",0,side*1.82f,1.75f,2.05f,accent);

        float px=-7.35f, pz=side*3.65f;
        for(int row=0;row<2;row++)
            for(int col=0;col<3;col++)
            {
                float x=px+(col-1)*.76f;
                float z=pz+(row-.5f)*1.02f;
                var card=Box(owner+" Prize "+(row*3+col+1),x,.13f,z,.65f,.10f,.90f,cardBack);
                Outline(owner+" Prize Edge "+(row*3+col+1),x,z,.65f,.90f,muted,.195f,.018f);
            }
        Label(owner+" Prize Label","PRIZE / 6",px,side*5.15f,3f,.42f,bright);

        Stack(owner+" Deck",7.40f,side*2.15f);
        Label(owner+" Deck Label","DECK",7.40f,side*3.42f,2.8f,.42f,bright);
        Outline(owner+" Discard",7.40f,side*4.80f,1.45f,1.95f,muted);
        Label(owner+" Discard Label","DISCARD",7.40f,side*6.08f,3.3f,.42f,bright);
        Label(owner+" Hand Label",owner=="Player"?"YOUR HAND":"OPPONENT HAND",0,side*6.53f,9.0f,.38f,muted);
    }

    static void Stack(string name,float x,float z)
    {
        for(int i=0;i<4;i++)
            Box(name+" Layer "+i,x+i*.025f,.10f+i*.055f,z,1.45f,.04f,1.95f,i==3?cardBack:muted);
        Outline(name+" Top Edge",x+.075f,z,1.45f,1.95f,bright,.30f,.025f);
    }

    static Material Mat(string name,Color c)
    {
        const string dir="Assets/Art/TcgTable";
        if(!AssetDatabase.IsValidFolder("Assets/Art")) AssetDatabase.CreateFolder("Assets","Art");
        if(!AssetDatabase.IsValidFolder(dir)) AssetDatabase.CreateFolder("Assets/Art","TcgTable");
        string path=dir+"/"+name.Replace(" ","")+".mat";
        var m=AssetDatabase.LoadAssetAtPath<Material>(path);
        if(m==null)
        {
            var shader=Shader.Find("Unlit/Color");
            if(shader==null)throw new InvalidOperationException("Unlit/Color shader unavailable.");
            m=new Material(shader); AssetDatabase.CreateAsset(m,path);
        }
        m.color=c; EditorUtility.SetDirty(m); return m;
    }

    static GameObject Box(string name,float x,float y,float z,float w,float h,float d,Material m)
    {
        var go=GameObject.CreatePrimitive(PrimitiveType.Cube);
        go.name=name;go.transform.SetParent(root);
        go.transform.position=new Vector3(x,y,z);go.transform.localScale=new Vector3(w,h,d);
        go.GetComponent<Renderer>().sharedMaterial=m;
        UnityEngine.Object.DestroyImmediate(go.GetComponent<Collider>());
        return go;
    }

    static void Outline(string name,float x,float z,float w,float h,Material m,float y=.085f,float t=.055f)
    {
        Box(name+" Left",x-w/2,y,z,t,.025f,h,m);
        Box(name+" Right",x+w/2,y,z,t,.025f,h,m);
        Box(name+" Top",x,y,z+h/2,w,.025f,t,m);
        Box(name+" Bottom",x,y,z-h/2,w,.025f,t,m);
    }

    static void Label(string name,string text,float x,float z,float maxWidth,float height,Material m)
    {
        var go=new GameObject(name);go.transform.SetParent(root);
        go.transform.position=new Vector3(x,.34f,z);go.transform.rotation=Quaternion.Euler(90,0,0);
        var tm=go.AddComponent<TextMesh>();
        tm.text=text;tm.fontSize=64;tm.characterSize=1;
        tm.anchor=TextAnchor.MiddleCenter;tm.alignment=TextAlignment.Center;tm.color=m.color;
        var bounds=go.GetComponent<Renderer>().bounds;
        float scale=Mathf.Min(maxWidth/Mathf.Max(bounds.size.x,.001f),height/Mathf.Max(bounds.size.z,.001f));
        go.transform.localScale=Vector3.one*scale;
    }
}
