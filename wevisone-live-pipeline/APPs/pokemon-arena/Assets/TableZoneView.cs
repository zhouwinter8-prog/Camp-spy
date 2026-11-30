using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

// Zone names use screen-sized type, so camera perspective cannot flatten their glyphs.
public class TableZoneView : MonoBehaviour
{
    class Zone { public TextMesh source; public RectTransform rect; public Text label; }
    readonly List<Zone> zones = new List<Zone>();
    CelebrationMatchView match;
    Canvas controls, labels;
    GameObject detail;
    Text title, status;
    Camera cameraView;
    Vector3 normalPosition;
    Quaternion normalRotation;
    float normalFov;
    bool expanded;
    Font font;

    public void Initialize(CelebrationMatchView owner, Canvas hud)
    {
        match=owner; controls=hud; cameraView=Camera.main;
        normalPosition=cameraView.transform.position;normalRotation=cameraView.transform.rotation;normalFov=cameraView.fieldOfView;
        font=Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
        var root=new GameObject("Readable table zones",typeof(Canvas),typeof(CanvasScaler));
        labels=root.GetComponent<Canvas>();labels.renderMode=RenderMode.ScreenSpaceCamera;labels.worldCamera=cameraView;labels.planeDistance=1.8f;labels.sortingOrder=24;labels.pixelPerfect=true;
        var scaler=root.GetComponent<CanvasScaler>();scaler.uiScaleMode=CanvasScaler.ScaleMode.ScaleWithScreenSize;scaler.referenceResolution=new Vector2(1024,768);scaler.matchWidthOrHeight=.5f;
        foreach(var source in GameObject.Find("Pokemon TCG Table").GetComponentsInChildren<TextMesh>())
        {
            source.GetComponent<Renderer>().enabled=false;
            if(!source.name.EndsWith(" Label")||source.name.Contains("Hand")||source.name.Contains("Active")||source.name.Contains("Bench"))continue;
            var panel=Panel(source.name,190,34);
            var text=Text(panel.transform,source.text,26,190,34);
            zones.Add(new Zone {source=source,rect=panel.GetComponent<RectTransform>(),label=text});
        }
        detail=new GameObject("Table view controls",typeof(RectTransform));detail.transform.SetParent(root.transform,false);
        var detailRect=detail.GetComponent<RectTransform>();detailRect.anchorMin=Vector2.zero;detailRect.anchorMax=Vector2.one;detailRect.offsetMin=detailRect.offsetMax=Vector2.zero;
        var top=Panel("Table heading",1024,76);top.transform.SetParent(detail.transform,false);Position(top.GetComponent<RectTransform>(),0,0);
        title=Text(top.transform,"TABLE VIEW",30,1024,36);
        status=Text(top.transform,"",24,1024,36);Position(status.rectTransform,0,38);
        var back=Panel("Return to actions",330,44);back.transform.SetParent(detail.transform,false);Position(back.GetComponent<RectTransform>(),8,716);
        Text(back.transform,"ACTIONS / BACK [T]",26,330,44);
        back.GetComponent<Image>().raycastTarget=true;var button=back.AddComponent<Button>();button.targetGraphic=back.GetComponent<Image>();button.onClick.AddListener(Toggle);
        root.AddComponent<GraphicRaycaster>();detail.SetActive(false);
    }
    public void Toggle()
    {
        expanded=!expanded;controls.gameObject.SetActive(!expanded);detail.SetActive(expanded);
        if(expanded){cameraView.transform.position=new Vector3(0,22,-12);cameraView.transform.LookAt(Vector3.zero);cameraView.fieldOfView=37;}
        else{cameraView.transform.SetPositionAndRotation(normalPosition,normalRotation);cameraView.fieldOfView=normalFov;}
        LateUpdate();
    }
    void Update(){if(Input.GetKeyDown(KeyCode.T))Toggle();}
    void LateUpdate()
    {
        if(labels==null)return;
        foreach(var zone in zones)
        {
            zone.rect.gameObject.SetActive(expanded);
            var point=cameraView.WorldToViewportPoint(zone.source.transform.position);
            zone.label.text=zone.source.text.Replace(" / "," ");
            const float width=190;
            Position(zone.rect,Mathf.Clamp(point.x*1024-width/2,8,1016-width),Mathf.Clamp((1-point.y)*768-17,80,674));
        }
        if(match.game!=null){title.text="POKEMON TCG / TABLE / TURN "+match.game.Turn;status.text=match.Multiplayer?match.PublicPrompt:match.game.Prompt;}
    }
    GameObject Panel(string name,float width,float height)
    {
        var go=new GameObject(name,typeof(RectTransform),typeof(Image));go.transform.SetParent(labels.transform,false);
        go.GetComponent<Image>().color=new Color(.008f,.018f,.025f,.96f);go.GetComponent<Image>().raycastTarget=false;
        go.GetComponent<RectTransform>().sizeDelta=new Vector2(width,height);Position(go.GetComponent<RectTransform>(),0,0);return go;
    }
    Text Text(Transform parent,string value,int size,float width,float height)
    {
        var go=new GameObject("Zone text",typeof(RectTransform),typeof(Text));go.transform.SetParent(parent,false);
        var text=go.GetComponent<Text>();text.font=font;text.fontStyle=FontStyle.Bold;text.fontSize=size;text.alignment=TextAnchor.MiddleCenter;text.color=Color.white;text.text=value;text.raycastTarget=false;
        text.rectTransform.sizeDelta=new Vector2(width,height);Position(text.rectTransform,0,0);return text;
    }
    static void Position(RectTransform rect,float x,float y){rect.anchorMin=rect.anchorMax=rect.pivot=new Vector2(0,1);rect.anchoredPosition=new Vector2(x,-y);}
    void OnDestroy(){if(labels!=null)Destroy(labels.gameObject);}
}
