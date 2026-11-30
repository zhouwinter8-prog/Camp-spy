using UnityEngine;
using UnityEngine.UI;
using UnityEngine.EventSystems;

// Camera-space UI is included in Camera.Render and the official simulator stream.
public class TcgTableUI : MonoBehaviour
{
    public ModernBattlePreview preview;
    public Texture2D[] cardFaces;
    public Renderer[] tableCards;
    public GameObject[] evolutionCardsInHand;
    Canvas canvas;
    Text title,result,mode;
    readonly Text[] stats=new Text[2];
    readonly RawImage[] cards=new RawImage[2];
    Font font;
    void Start()
    {
        font=Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
        var root=new GameObject("Camera HUD",typeof(RectTransform),typeof(Canvas),typeof(CanvasScaler),typeof(GraphicRaycaster));
        canvas=root.GetComponent<Canvas>();canvas.renderMode=RenderMode.ScreenSpaceCamera;canvas.worldCamera=Camera.main;canvas.planeDistance=2;canvas.sortingOrder=10;
        var scaler=root.GetComponent<CanvasScaler>();scaler.uiScaleMode=CanvasScaler.ScaleMode.ScaleWithScreenSize;scaler.referenceResolution=new Vector2(1024,768);scaler.matchWidthOrHeight=.5f;
        if(FindObjectOfType<EventSystem>()==null)new GameObject("Table input",typeof(EventSystem),typeof(StandaloneInputModule));
        Panel("Header",0,0,1024,74);
        title=Label("Turn",0,4,1024,27,21);result=Label("Result",10,34,1004,36,14);
        for(int side=0;side<2;side++)
        {
            float x=side==0?10:854;Panel("Player "+side,x,100,160,209);
            var image=new GameObject("Current card",typeof(RectTransform),typeof(RawImage));Place(image,x+46,107,68,95);cards[side]=image.GetComponent<RawImage>();
            stats[side]=Label("Card state",x+4,207,152,96,14);
        }
        Panel("Simulated camera",0,641,1024,49);
        string[] scanLabels={"1 SCAN CHARMANDER","2 SCAN BULBASAUR","3 SCAN CHARMELEON","4 SCAN IVYSAUR"};
        string[] scanCards={"me02-011","me01-001","me02-012","me01-002"};
        for(int i=0;i<4;i++)
        {
            float x=10+i*253;var go=Panel(scanLabels[i],x,649,243,32);go.GetComponent<Image>().color=new Color(.13f,.24f,.20f);
            var button=go.AddComponent<Button>();button.targetGraphic=go.GetComponent<Image>();string card=scanCards[i];
            button.onClick.AddListener(()=>{var input=FindObjectOfType<PhoneCardInput>();if(input!=null)input.SimulateScan(card);});
            Label(scanLabels[i],x,649,243,32,14).raycastTarget=false;
        }
        Panel("Actions",0,691,1024,77);
        string[] labels={"A  ATTACK","E  EVOLVE","N  END TURN","SPACE  DEMO","R  RESET"};
        string[] commands={"attack","evolve","pass","demo","reset"};
        for(int i=0;i<5;i++)
        {
            float x=10+i*203;var go=Panel(labels[i],x,700,192,35);go.GetComponent<Image>().color=new Color(.10f,.22f,.28f,.98f);
            var b=go.AddComponent<Button>();b.targetGraphic=go.GetComponent<Image>();string cmd=commands[i];b.onClick.AddListener(()=>preview.PerformAction(cmd));
            Label(labels[i],x,700,192,35,16).raycastTarget=false;
        }
        mode=Label("Mode",0,741,1024,20,12);
    }
    void LateUpdate()
    {
        if(title==null||preview==null)return;
        var battle=preview.battle;title.text=battle.Finished?"KNOCKOUT":"POKEMON TCG / "+battle.fighters[battle.active].Name.ToUpperInvariant()+" TURN";
        result.text=battle.last;
        mode.text="PRESET ENERGY + HAND / "+(string.IsNullOrEmpty(PhoneCardInput.LastCard)?"SCAN A CARD":(PhoneCardInput.Source+": "+PhoneCardInput.LastCard));
        for(int side=0;side<2;side++)
        {
            var f=battle.fighters[side];cards[side].texture=cardFaces[side*2+(f.evolved?1:0)];
            if(tableCards!=null && tableCards.Length>side && tableCards[side]!=null)
                tableCards[side].material.mainTexture=cards[side].texture;
            if(evolutionCardsInHand!=null && evolutionCardsInHand.Length>side && evolutionCardsInHand[side]!=null)
                evolutionCardsInHand[side].SetActive(!f.evolved);
            stats[side].text=f.Name+"  "+f.Hp+"/"+f.MaxHp+" HP\n"+f.energy+(f.fire?" FIRE ENERGY":" GRASS ENERGY")+"\n"+f.Move+"\n"+f.Power+" DAMAGE";
        }
    }
    void Place(GameObject go,float x,float y,float w,float h)
    {
        go.transform.SetParent(canvas.transform,false);var rt=go.GetComponent<RectTransform>();rt.anchorMin=rt.anchorMax=new Vector2(0,1);rt.pivot=new Vector2(0,1);rt.anchoredPosition=new Vector2(x,-y);rt.sizeDelta=new Vector2(w,h);
    }
    GameObject Panel(string name,float x,float y,float w,float h)
    {
        var go=new GameObject(name,typeof(RectTransform),typeof(Image));Place(go,x,y,w,h);go.GetComponent<Image>().color=new Color(.025f,.045f,.07f,.93f);return go;
    }
    Text Label(string name,float x,float y,float w,float h,int size)
    {
        var go=new GameObject(name,typeof(RectTransform),typeof(Text));Place(go,x,y,w,h);var t=go.GetComponent<Text>();t.font=font;t.fontSize=size;t.alignment=TextAnchor.MiddleCenter;t.color=new Color(.90f,.95f,1);t.text=name;t.raycastTarget=false;return t;
    }
}
