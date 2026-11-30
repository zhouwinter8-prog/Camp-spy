using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using System.Collections.Generic;

public static class BuildArena
{
    private const string ArtPath = "Assets/Art/Generated";

    [MenuItem("IrisView/Create 3D Arena Demo")]
    public static void Create()
    {
        EnsureFolder();
        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
        var materials = CreateMaterials();
        CreateEnvironment(materials);
        CreateBattleSurface(materials);
        CreateCards(materials);
        CreateCenterHologram(materials);
        CreateText(materials);
        CreateLighting();
        var director = new GameObject("Arena Demo Director");
        director.AddComponent<ArenaDemoController>();
        EditorSceneManager.SaveScene(scene, "Assets/Arena.unity");
        AssetDatabase.SaveAssets();
        AssetDatabase.Refresh();
        Debug.Log("IrisView 3D Arena Demo created at Assets/Arena.unity");
    }

    private static void EnsureFolder()
    {
        if (!AssetDatabase.IsValidFolder("Assets/Art")) AssetDatabase.CreateFolder("Assets", "Art");
        if (!AssetDatabase.IsValidFolder(ArtPath)) AssetDatabase.CreateFolder("Assets/Art", "Generated");
    }

    private static Dictionary<string, Material> CreateMaterials()
    {
        var m = new Dictionary<string, Material>();
        m["floor"] = Material("Arena Floor", new Color(0.025f, 0.055f, 0.09f), 0.45f, 0.78f);
        m["platform"] = Material("Platform Blue", new Color(0.06f, 0.18f, 0.29f), 0.65f, 0.82f);
        m["edge"] = Emissive("Edge Cyan", new Color(0.02f, 0.75f, 1f), 2.6f);
        m["pink"] = Emissive("Psychic Pink", new Color(1f, 0.11f, 0.58f), 3.2f);
        m["violet"] = Emissive("Psychic Violet", new Color(0.42f, 0.18f, 1f), 3.2f);
        m["gold"] = Emissive("Prize Gold", new Color(1f, 0.53f, 0.08f), 2.8f);
        m["cardBlue"] = Material("Card Blue", new Color(0.08f, 0.32f, 0.58f), 0.25f, 0.6f);
        m["cardPink"] = Material("Card Pink", new Color(0.55f, 0.08f, 0.32f), 0.25f, 0.6f);
        m["cardTopBlue"] = Material("Card Face Blue", new Color(0.18f, 0.62f, 0.9f), 0.1f, 0.52f);
        m["cardTopPink"] = Material("Card Face Pink", new Color(0.94f, 0.22f, 0.5f), 0.1f, 0.52f);
        m["white"] = Emissive("Holo White", new Color(0.65f, 0.9f, 1f), 2.2f);
        m["dark"] = Material("Dark Trim", new Color(0.008f, 0.012f, 0.025f), 0.7f, 0.9f);
        return m;
    }

    private static Material Material(string name, Color color, float metallic, float smoothness)
    {
        var path = ArtPath + "/" + name.Replace(" ", "") + ".mat";
        var material = AssetDatabase.LoadAssetAtPath<Material>(path);
        if (material == null)
        {
            material = new Material(Shader.Find("Standard"));
            AssetDatabase.CreateAsset(material, path);
        }
        material.color = color;
        material.SetFloat("_Metallic", metallic);
        material.SetFloat("_Glossiness", smoothness);
        return material;
    }

    private static Material Emissive(string name, Color color, float intensity)
    {
        var material = Material(name, color, 0.15f, 0.65f);
        material.EnableKeyword("_EMISSION");
        material.SetColor("_EmissionColor", color * intensity);
        return material;
    }

    private static GameObject Cube(string name, Vector3 position, Vector3 scale, Material material)
    {
        var go = GameObject.CreatePrimitive(PrimitiveType.Cube);
        go.name = name;
        go.transform.position = position;
        go.transform.localScale = scale;
        go.GetComponent<Renderer>().sharedMaterial = material;
        return go;
    }

    private static GameObject Cylinder(string name, Vector3 position, Vector3 scale, Material material)
    {
        var go = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
        go.name = name;
        go.transform.position = position;
        go.transform.localScale = scale;
        go.GetComponent<Renderer>().sharedMaterial = material;
        return go;
    }

    private static void CreateEnvironment(Dictionary<string, Material> m)
    {
        Cube("Arena Base", new Vector3(0, -0.65f, 0), new Vector3(15, 1, 12), m["floor"]);
        Cube("Arena Inner Deck", new Vector3(0, -0.08f, 0), new Vector3(13.5f, 0.22f, 10.5f), m["platform"]);
        for (int i = -5; i <= 5; i++) Cube("Deck Grid X " + i, new Vector3(i * 1.15f, 0.045f, 0), new Vector3(0.018f, 0.025f, 9.8f), m["edge"]);
        for (int i = -4; i <= 4; i++) Cube("Deck Grid Z " + i, new Vector3(0, 0.05f, i * 1.15f), new Vector3(12.8f, 0.025f, 0.018f), m["edge"]);
        var corners = new[] { new Vector3(-6.3f, 1.0f, -4.6f), new Vector3(6.3f, 1.0f, -4.6f), new Vector3(-6.3f, 1.0f, 4.6f), new Vector3(6.3f, 1.0f, 4.6f) };
        foreach (var p in corners)
        {
            Cylinder("Neon Pillar", p, new Vector3(0.22f, 2.2f, 0.22f), m["violet"]);
            Cylinder("Pillar Cap", p + Vector3.up * 2.25f, new Vector3(0.42f, 0.12f, 0.42f), m["edge"]);
        }
    }

    private static void CreateBattleSurface(Dictionary<string, Material> m)
    {
        CreateRing("Outer Arena Ring", new Vector3(0, 0.14f, 0), 6.0f, 0.08f, m["edge"]);
        CreateRing("Battle Ring", new Vector3(0, 0.18f, 0), 3.1f, 0.07f, m["pink"]);
        Cube("Battle Core", new Vector3(0, 0.12f, 0), new Vector3(4.4f, 0.06f, 1.8f), m["dark"]);
        Cube("Player Zone", new Vector3(0, 0.16f, -3.15f), new Vector3(10.4f, 0.055f, 2.0f), m["cardBlue"]);
        Cube("Enemy Zone", new Vector3(0, 0.16f, 3.15f), new Vector3(10.4f, 0.055f, 2.0f), m["cardPink"]);
        for (int i = -3; i <= 3; i++)
        {
            CreateRing("Player Slot " + i, new Vector3(i * 1.25f, 0.23f, -3.15f), 0.42f, 0.035f, m["edge"]);
            CreateRing("Enemy Slot " + i, new Vector3(i * 1.25f, 0.23f, 3.15f), 0.42f, 0.035f, m["gold"]);
        }
    }

    private static void CreateCards(Dictionary<string, Material> m)
    {
        CreateCard("Player Card", new Vector3(0, 0.48f, -2.25f), m["cardBlue"], m["cardTopBlue"], "PLAYER");
        CreateCard("Enemy Card", new Vector3(0, 0.48f, 2.25f), m["cardPink"], m["cardTopPink"], "ENEMY");
        CreateCard("Bench Card A", new Vector3(-2.0f, 0.44f, -3.15f), m["cardBlue"], m["cardTopBlue"], "BENCH");
        CreateCard("Bench Card B", new Vector3(2.0f, 0.44f, 3.15f), m["cardPink"], m["cardTopPink"], "BENCH");
    }

    private static void CreateCard(string name, Vector3 position, Material body, Material face, string label)
    {
        var card = Cube(name, position, new Vector3(1.72f, 0.12f, 2.35f), body);
        card.AddComponent<CardFloat>();
        var top = Cube(name + " Face", position + Vector3.up * 0.08f, new Vector3(1.56f, 0.035f, 2.18f), face);
        top.transform.SetParent(card.transform);
        var stripe = Cube(name + " Stripe", position + Vector3.up * 0.115f, new Vector3(1.25f, 0.018f, 0.12f), body);
        stripe.transform.SetParent(card.transform);
        var gem = GameObject.CreatePrimitive(PrimitiveType.Sphere);
        gem.name = name + " Energy Gem";
        gem.transform.position = position + Vector3.up * 0.24f;
        gem.transform.localScale = Vector3.one * 0.26f;
        gem.GetComponent<Renderer>().sharedMaterial = body;
        gem.transform.SetParent(card.transform);
        AddLabel(name + " Label", label, position + Vector3.up * 0.17f + Vector3.back * 0.78f, face);
    }

    private static void CreateCenterHologram(Dictionary<string, Material> m)
    {
        var core = GameObject.CreatePrimitive(PrimitiveType.Sphere);
        core.name = "Battle Hologram Core";
        core.transform.position = new Vector3(0, 1.25f, 0);
        core.transform.localScale = Vector3.one * 0.72f;
        core.GetComponent<Renderer>().sharedMaterial = m["white"];
        core.AddComponent<CorePulse>();
        CreateRing("Hologram Ring A", new Vector3(0, 1.25f, 0), 1.25f, 0.05f, m["pink"]);
        CreateRing("Hologram Ring B", new Vector3(0, 1.25f, 0), 1.25f, 0.05f, m["edge"]).transform.rotation = Quaternion.Euler(90, 0, 0);
        CreateRing("Hologram Ring C", new Vector3(0, 1.25f, 0), 1.7f, 0.035f, m["violet"]).transform.rotation = Quaternion.Euler(90, 0, 0);
    }

    private static void CreateText(Dictionary<string, Material> m)
    {
        AddLabel("Title", "IRISVIEW // CARD ARENA", new Vector3(-4.6f, 3.1f, 1.2f), m["white"], 0.42f);
        AddLabel("PlayerLabel", "PLAYER  /  PSYCHIC DECK", new Vector3(-4.4f, 0.35f, -4.35f), m["white"], 0.25f);
        AddLabel("EnemyLabel", "ENEMY  /  FAIRY DECK", new Vector3(-4.2f, 0.35f, 4.35f), m["gold"], 0.25f);
    }

    private static void AddLabel(string name, string text, Vector3 position, Material material, float size = 0.3f)
    {
        var go = new GameObject(name);
        go.transform.position = position;
        var tm = go.AddComponent<TextMesh>();
        tm.text = text;
        tm.fontSize = 64;
        tm.characterSize = size;
        tm.anchor = TextAnchor.MiddleCenter;
        tm.alignment = TextAlignment.Center;
        tm.color = material.color;
        go.transform.rotation = Quaternion.Euler(90, 0, 0);
    }

    private static void CreateLighting()
    {
        RenderSettings.ambientMode = UnityEngine.Rendering.AmbientMode.Flat;
        RenderSettings.ambientLight = new Color(0.055f, 0.08f, 0.14f);
        RenderSettings.fog = true;
        RenderSettings.fogColor = new Color(0.015f, 0.025f, 0.065f);
        RenderSettings.fogDensity = 0.012f;
        var keyObject = new GameObject("Key Light");
        var key = keyObject.AddComponent<Light>();
        key.type = LightType.Directional;
        key.color = new Color(0.63f, 0.78f, 1f);
        key.intensity = 1.35f;
        keyObject.transform.rotation = Quaternion.Euler(48, -32, 0);
        PointLight("Cyan Light", new Vector3(-4, 3.5f, -2), new Color(0.05f, 0.55f, 1f), 9f, 4.5f);
        PointLight("Pink Light", new Vector3(4, 3.5f, 2), new Color(1f, 0.05f, 0.34f), 10f, 4.5f);
        var cameraObject = new GameObject("Main Camera");
        var camera = cameraObject.AddComponent<Camera>();
        camera.tag = "MainCamera";
        camera.fieldOfView = 48f;
        camera.nearClipPlane = 0.1f;
        camera.farClipPlane = 80f;
        camera.backgroundColor = new Color(0.008f, 0.012f, 0.03f);
        camera.transform.position = new Vector3(0, 12.5f, -15.5f);
        camera.transform.LookAt(new Vector3(0, 0, 0.6f));
    }

    private static void PointLight(string name, Vector3 position, Color color, float range, float intensity)
    {
        var go = new GameObject(name);
        go.transform.position = position;
        var light = go.AddComponent<Light>();
        light.type = LightType.Point;
        light.color = color;
        light.range = range;
        light.intensity = intensity;
    }

    private static GameObject CreateRing(string name, Vector3 position, float majorRadius, float tubeRadius, Material material)
    {
        var go = new GameObject(name);
        go.transform.position = position;
        var meshFilter = go.AddComponent<MeshFilter>();
        var meshRenderer = go.AddComponent<MeshRenderer>();
        meshFilter.sharedMesh = TorusMesh(majorRadius, tubeRadius, 48, 10);
        meshRenderer.sharedMaterial = material;
        return go;
    }

    private static Mesh TorusMesh(float major, float minor, int majorSegments, int minorSegments)
    {
        var mesh = new Mesh { name = "GeneratedTorus" };
        var vertices = new Vector3[majorSegments * minorSegments];
        var normals = new Vector3[vertices.Length];
        var triangles = new int[majorSegments * minorSegments * 6];
        for (int i = 0; i < majorSegments; i++)
        {
            var u = i * Mathf.PI * 2f / majorSegments;
            for (int j = 0; j < minorSegments; j++)
            {
                var v = j * Mathf.PI * 2f / minorSegments;
                var index = i * minorSegments + j;
                var radial = new Vector3(Mathf.Cos(u), 0, Mathf.Sin(u));
                vertices[index] = radial * (major + minor * Mathf.Cos(v)) + Vector3.up * (minor * Mathf.Sin(v));
                normals[index] = radial * Mathf.Cos(v) + Vector3.up * Mathf.Sin(v);
                var ni = ((i + 1) % majorSegments) * minorSegments + j;
                var nj = i * minorSegments + ((j + 1) % minorSegments);
                var nn = ((i + 1) % majorSegments) * minorSegments + ((j + 1) % minorSegments);
                var t = index * 6;
                triangles[t] = index; triangles[t + 1] = ni; triangles[t + 2] = nn;
                triangles[t + 3] = index; triangles[t + 4] = nn; triangles[t + 5] = nj;
            }
        }
        mesh.vertices = vertices;
        mesh.normals = normals;
        mesh.triangles = triangles;
        mesh.RecalculateBounds();
        return mesh;
    }
}
