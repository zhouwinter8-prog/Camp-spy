using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using UnityEngine.UI;
using CelebrationTcg;

// Observe committed rule results, including follow-up target/discard choices.
// Presentation never changes the game state or reads either player's hidden hand.
public class BattleFeedback : MonoBehaviour {
 public class Before {public Monster monster;public int damage,card;public string name;public Vector3 position;public GameObject actor;}
 readonly Queue<string> notices=new Queue<string>();
 readonly List<GameObject> transient=new List<GameObject>();
 Canvas canvas;Text banner;Text[] hp=new Text[2];CelebrationMatchView match;float until;
 public void Initialize(CelebrationMatchView owner){match=owner;var root=new GameObject("Battle feedback",typeof(Canvas),typeof(CanvasScaler));canvas=root.GetComponent<Canvas>();canvas.renderMode=RenderMode.ScreenSpaceCamera;canvas.worldCamera=Camera.main;canvas.planeDistance=1.5f;canvas.sortingOrder=30;
 var scaler=root.GetComponent<CanvasScaler>();scaler.uiScaleMode=CanvasScaler.ScaleMode.ScaleWithScreenSize;scaler.referenceResolution=new Vector2(1024,768);scaler.matchWidthOrHeight=.5f;
 banner=Label("",new Vector2(512,670),new Vector2(980,74),30);banner.transform.parent.gameObject.SetActive(false);
 for(int s=0;s<2;s++)hp[s]=Label("",new Vector2(s==0?210:814,104),new Vector2(404,68),24);
 }
 Text Label(string value,Vector2 pos,Vector2 size,int fontSize){var root=new GameObject("Battle text",typeof(RectTransform),typeof(Image));root.transform.SetParent(canvas.transform,false);var r=root.GetComponent<RectTransform>();r.anchorMin=r.anchorMax=new Vector2(0,1);r.pivot=new Vector2(.5f,.5f);r.anchoredPosition=new Vector2(pos.x,-pos.y);r.sizeDelta=size;var bg=root.GetComponent<Image>();bg.color=new Color(0,.012f,.018f,.94f);bg.raycastTarget=false;
 var go=new GameObject("Text",typeof(RectTransform),typeof(Text));go.transform.SetParent(root.transform,false);var tr=go.GetComponent<RectTransform>();tr.anchorMin=Vector2.zero;tr.anchorMax=Vector2.one;tr.offsetMin=new Vector2(6,2);tr.offsetMax=new Vector2(-6,-2);var t=go.GetComponent<Text>();t.font=Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");t.fontSize=fontSize;t.fontStyle=FontStyle.Bold;t.alignment=TextAnchor.MiddleCenter;t.color=Color.white;t.raycastTarget=false;t.verticalOverflow=VerticalWrapMode.Overflow;t.text=value;return t;}
 public List<Before> Capture(Game game,Dictionary<Monster,GameObject> actors){return game.P.SelectMany(p=>p.All).Select(m=>{GameObject a;actors.TryGetValue(m,out a);return new Before{monster=m,damage=m.Damage,card=m.Stack.Last().Uid,name=m.D.Name,position=a!=null?a.transform.position:Vector3.zero,actor=a};}).ToList();}
 public void Present(List<Before> before,string tag,string action,int side){var game=match.game;var living=new HashSet<Monster>(game.P.SelectMany(p=>p.All));
 if(tag=="attack"){string move=action.StartsWith("Attack: ")?action.Substring(8):action;notices.Enqueue("P"+(side+1)+" / "+move);var effect=new GameObject("Card move choreography");transient.Add(effect);var source=before.FirstOrDefault(b=>b.monster==game.P[side].Active);effect.AddComponent<CardMoveEffects>().Play(move,match.table.activeSlots[side].position,match.table.activeSlots[1-side].position,source==null?null:source.actor);}
 foreach(var b in before){int damage=b.monster.Damage-b.damage;bool ko=!living.Contains(b.monster)&&b.monster.Hp<=0;bool evolved=living.Contains(b.monster)&&b.card!=b.monster.Stack.Last().Uid;
 if(damage>0)StartCoroutine(Hit(b.position,damage,tag=="attack"?.7f:0));
 if(evolved){notices.Enqueue(b.name+" > "+b.monster.D.Name+" / EVOLVED");StartCoroutine(Pulse(b.position,new Color(.6f,1,1)));}
 if(ko){notices.Enqueue(b.name+" / KNOCKED OUT");StartCoroutine(FloatText(b.position,"KNOCKED OUT",true));if(b.actor!=null){var ghost=Instantiate(b.actor);ghost.name="KO visual";transient.Add(ghost);StartCoroutine(Fall(ghost));}}
 }
 if(game.Finished)notices.Enqueue(game.Prompt);
 }
 IEnumerator Hit(Vector3 position,int damage,float delay){if(delay>0)yield return new WaitForSecondsRealtime(delay);StartCoroutine(FloatText(position,"-"+damage+" HP",false));StartCoroutine(Pulse(position,new Color(1,.55f,.12f)));}
 void Update(){if(match==null||match.game==null)return;transient.RemoveAll(o=>o==null);for(int s=0;s<2;s++){var p=match.game.P[s];hp[s].transform.parent.gameObject.SetActive(!match.game.SettingUp);hp[s].text=p.Active==null?"P"+(s+1)+(match.game.Finished?" / Match finished":" / Choose Active"):"P"+(s+1)+"  "+p.Active.D.Name+"\nHP "+Math.Max(0,p.Active.Hp)+" / "+p.Active.D.Hp;}
 if(Time.unscaledTime>=until){if(notices.Count>0){banner.text=notices.Dequeue();banner.transform.parent.gameObject.SetActive(true);banner.gameObject.SetActive(true);until=Time.unscaledTime+2.4f;}else banner.transform.parent.gameObject.SetActive(false);}}
 IEnumerator FloatText(Vector3 position,string text,bool ko){var v=Camera.main.WorldToViewportPoint(position+Vector3.up*2);var label=Label(text,new Vector2(Mathf.Clamp(v.x*1024,160,864),Mathf.Clamp((1-v.y)*768,160,590)),new Vector2(300,64),ko?28:38);var root=label.transform.parent.gameObject;transient.Add(root);var rect=root.GetComponent<RectTransform>();var start=rect.anchoredPosition;for(float t=0;t<2.2f;t+=Time.unscaledDeltaTime){rect.anchoredPosition=start+Vector2.up*(20*t);yield return null;}transient.Remove(root);Destroy(root);}
 IEnumerator Pulse(Vector3 at,Color color){var ring=new GameObject("Feedback ring");var line=ring.AddComponent<LineRenderer>();var material=new Material(Shader.Find("Sprites/Default"));material.color=Color.white;line.sharedMaterial=material;line.positionCount=49;line.useWorldSpace=true;line.numCornerVertices=3;transient.Add(ring);
 for(float t=0;t<1.1f;t+=Time.unscaledDeltaTime){float u=t/1.1f;Color c=color;c.a=(1-u)*.85f;line.startColor=line.endColor=c;line.startWidth=line.endWidth=.12f*(1-u)+.025f;float radius=.65f+u*1.7f;for(int k=0;k<=48;k++){float a=k/48f*Mathf.PI*2;line.SetPosition(k,at+new Vector3(Mathf.Cos(a)*radius,.22f,Mathf.Sin(a)*radius));}yield return null;}
 transient.Remove(ring);Destroy(material);Destroy(ring);}
 IEnumerator Fall(GameObject ghost){var start=ghost.transform.position;var rotation=ghost.transform.rotation;for(float t=0;t<1.4f;t+=Time.unscaledDeltaTime){ghost.transform.position=start+Vector3.down*t*.5f;ghost.transform.rotation=rotation*Quaternion.Euler(0,0,t*65);ghost.transform.localScale*=Mathf.Pow(.7f,Time.unscaledDeltaTime);yield return null;}transient.Remove(ghost);Destroy(ghost);}
 public void Clear(){StopAllCoroutines();notices.Clear();foreach(var o in transient)if(o!=null){var renderer=o.GetComponent<Renderer>();if(renderer!=null&&o.name=="Feedback ring")Destroy(renderer.sharedMaterial);Destroy(o);}transient.Clear();if(banner!=null)banner.transform.parent.gameObject.SetActive(false);until=0;}
 void OnDestroy(){Clear();if(canvas!=null)Destroy(canvas.gameObject);}
}
