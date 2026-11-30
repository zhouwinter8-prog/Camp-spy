using UnityEditor;
using UnityEditor.SceneManagement;
public static class PersonalAgentPlay {
    public static void Start() {
        EditorSceneManager.OpenScene("Assets/Scenes/PreconstructedTcgTable.unity");
        EditorApplication.EnterPlaymode();
    }
}
