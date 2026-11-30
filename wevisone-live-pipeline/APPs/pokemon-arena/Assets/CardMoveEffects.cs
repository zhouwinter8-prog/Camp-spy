using System.Collections;
using System.Collections.Generic;
using UnityEngine;

// Geometric move choreography remains readable on the official monochrome display.
public class CardMoveEffects : MonoBehaviour {
 public static string Style(string move){
  if(move=="Call for Family"||move=="Minor Errand-Running")return "support";
  if(move=="Flamethrower"||move=="Steady Firebreathing"||move=="V-Flame")return "fire";
  if(move=="Electrobullet"||move=="Energized Storm")return "electric";
  if(move=="Solar Beatdown"||move=="Whirling Envy")return "psychic";
  if(move=="Lunatic Claw"||move=="Clutch")return "claw";
  if(move=="Fighting Wings"||move=="Sky Return"||move=="Dark Feather")return "wind";
  return "melee";
 }
 GameObject root;Material material;Transform model;Vector3 original;bool restored;
 Color primary,secondary;MaterialPropertyBlock tint;
 void Awake(){tint=new MaterialPropertyBlock();}
 void Palette(string style,string move){
  switch(style){
   case "fire":primary=new Color(1,.16f,.025f);secondary=new Color(1,.78f,.08f);break;
   case "electric":primary=new Color(1,.84f,.04f);secondary=new Color(.12f,.65f,1);break;
   case "psychic":primary=new Color(.65f,.12f,1);secondary=new Color(1,.25f,.75f);break;
   case "claw":primary=new Color(.5f,.2f,1);secondary=new Color(.95f,.35f,.72f);break;
   case "wind":primary=new Color(.12f,.95f,.65f);secondary=new Color(.25f,.7f,1);break;
   case "support":primary=new Color(.15f,1,.4f);secondary=new Color(1,.8f,.15f);break;
   default:primary=new Color(1,.45f,.08f);secondary=new Color(1,.85f,.3f);break;
  }
  if(move=="Dark Feather"){primary=new Color(.38f,.16f,.8f);secondary=new Color(.8f,.28f,.95f);}
 }
 void Shade(float u){
  float alpha=Mathf.SmoothStep(0,1,u/.1f)*(1-Mathf.SmoothStep(.72f,1,u));
  for(int i=0;i<lines.Count;i++){Color a=i%2==0?primary:secondary,b=i%2==0?secondary:primary;a.a=alpha;b.a=alpha*.8f;lines[i].startColor=a;lines[i].endColor=b;}
  for(int i=0;i<pieces.Count;i++){Color c=Color.Lerp(primary,secondary,(i%5)/4f);c.a=alpha*.85f;tint.SetColor("_Color",c);pieces[i].GetComponent<Renderer>().SetPropertyBlock(tint);}
 }
 readonly List<Transform> pieces=new List<Transform>();readonly List<LineRenderer> lines=new List<LineRenderer>();
 public void Play(string move,Vector3 from,Vector3 to,GameObject actor){StartCoroutine(Animate(move,from,to,actor));}
 Transform Piece(PrimitiveType type){var o=GameObject.CreatePrimitive(type);Destroy(o.GetComponent<Collider>());o.transform.SetParent(root.transform,false);o.GetComponent<Renderer>().sharedMaterial=material;pieces.Add(o.transform);return o.transform;}
 LineRenderer Line(int count,float width){var o=new GameObject("Move stroke");o.transform.SetParent(root.transform,false);var l=o.AddComponent<LineRenderer>();l.sharedMaterial=material;l.positionCount=count;l.startWidth=l.endWidth=width;l.useWorldSpace=true;lines.Add(l);return l;}
 IEnumerator Animate(string move,Vector3 from,Vector3 to,GameObject actor){string style=Style(move);Palette(style,move);root=new GameObject(move+" choreography");root.transform.SetParent(transform,false);material=new Material(Shader.Find("PokemonArena/MoveGlow"));material.color=Color.white;
 if(actor!=null&&actor.transform.childCount>0){model=actor.transform.GetChild(0);original=model.localPosition;}
 from+=Vector3.up*1.7f;to+=Vector3.up*1.7f;var dir=(to-from).normalized;var right=Vector3.Cross(dir,Vector3.up).normalized;
 if(style=="fire")for(int i=0;i<18;i++)Piece(PrimitiveType.Sphere);
 else if(style=="electric"){for(int i=0;i<3;i++)Line(12,.10f);if(move=="Electrobullet")Piece(PrimitiveType.Sphere);}
 else if(style=="psychic"||style=="support"||style=="wind")for(int i=0;i<3;i++)Line(41,.08f);
 else if(style=="claw")for(int i=0;i<3;i++)Line(3,.16f);
 else {for(int i=0;i<4;i++)Line(2,.09f);Piece(PrimitiveType.Sphere);}
 if(move=="Dark Feather")for(int i=0;i<9;i++)Piece(PrimitiveType.Cube);
 float duration=style=="support"?1.8f:1.5f;
 for(float time=0;time<duration;time+=Time.unscaledDeltaTime){float u=time/duration;float flight=Mathf.Clamp01((u-.18f)/.55f);float power=Mathf.Sin(Mathf.PI*u);
 if(model!=null){var worldOffset=style=="melee"?dir*(Mathf.Sin(flight*Mathf.PI)*Vector3.Distance(from,to)*.65f):Vector3.up*(power*.3f);model.localPosition=original+model.parent.InverseTransformVector(worldOffset);}
 if(style=="fire")for(int i=0;i<pieces.Count;i++){float v=Mathf.Repeat(flight*1.5f-i*.035f,1);var p=pieces[i];float fork=move=="V-Flame"?(i%2==0?1:-1)*v*1.5f:0;p.position=Vector3.Lerp(from,to,v)+right*(fork+Mathf.Sin(i*2.4f+time*9)*v*.45f)+Vector3.up*Mathf.Sin(i+time*8)*v*.3f;p.localScale=Vector3.one*(.12f+v*.7f)*power;}
 else if(style=="electric"){for(int j=0;j<lines.Count;j++)for(int k=0;k<12;k++){float v=k/11f;float zig=(k==0||k==11)?0:Mathf.Sin(k*11+j*7+Mathf.Floor(time*18))*.5f;Vector3 start=move=="Energized Storm"?to+Vector3.up*5+right*(j-1)*1.4f:from;Vector3 end=move=="Electrobullet"?Vector3.Lerp(from,to,flight):to;lines[j].SetPosition(k,Vector3.Lerp(start,end,v)+right*(zig+j*.13f)+Vector3.up*zig*.6f);}if(pieces.Count>0){pieces[0].position=Vector3.Lerp(from,to,flight);pieces[0].localScale=Vector3.one*(.5f+power*.4f);}}
 else if(style=="psychic"||style=="support"||style=="wind")for(int j=0;j<3;j++)for(int k=0;k<=40;k++){float angle=k/40f*Mathf.PI*2+time*(j+1);float radius=(.3f+power*(1.1f+j*.25f));Vector3 center=style=="support"?from+Vector3.up*(j*.6f):Vector3.Lerp(from,to,flight)+dir*(j*.45f);Vector3 offset=style=="support"?new Vector3(Mathf.Cos(angle),0,Mathf.Sin(angle))*radius:(right*Mathf.Cos(angle)+Vector3.up*Mathf.Sin(angle))*radius;lines[j].SetPosition(k,center+offset);}
 else if(style=="claw")for(int j=0;j<3;j++){Vector3 center=to+right*((j-1)*.65f);lines[j].SetPosition(0,center-right*.7f+Vector3.up*1.2f);lines[j].SetPosition(1,center+Vector3.down*(flight*1.8f-.9f));lines[j].SetPosition(2,center+right*.7f+Vector3.down*flight*1.2f);lines[j].startWidth=lines[j].endWidth=.18f*power;}
 else{pieces[0].position=Vector3.Lerp(from,to,flight);pieces[0].localScale=Vector3.one*(power*.65f);for(int j=0;j<4;j++){var p=Vector3.Lerp(from,to,flight)+right*((j-1.5f)*.45f);lines[j].SetPosition(0,p-dir*1.7f);lines[j].SetPosition(1,p);}}
 if(style=="wind")for(int j=0;j<3;j++)for(int k=0;k<=40;k++){float v=k/40f;float a=v*Mathf.PI*4+time*12+j*2;float radius=(.2f+v*.9f)*power;lines[j].SetPosition(k,Vector3.Lerp(from,to,flight)+dir*((v-.5f)*3)+right*Mathf.Cos(a)*radius+Vector3.up*Mathf.Sin(a)*radius);}
 if(move=="Dark Feather")for(int i=0;i<pieces.Count;i++){float v=Mathf.Clamp01(flight*1.6f-i*.07f);pieces[i].position=Vector3.Lerp(from,to,v)+right*Mathf.Sin(i*2.3f)*power+Vector3.up*Mathf.Cos(i*1.4f)*power;pieces[i].rotation=Quaternion.LookRotation(dir)*Quaternion.Euler(0,0,time*180+i*40);pieces[i].localScale=new Vector3(.1f,.4f,1)*power;}
 if(move=="Solar Beatdown")for(int j=0;j<3;j++)for(int k=0;k<=40;k++){float a=k/40f*Mathf.PI*2;float radius=(.5f+j*.3f)*power;Vector3 center=j==2?Vector3.Lerp(from+Vector3.up*3,to,flight):from+Vector3.up*3;lines[j].SetPosition(k,center+(right*Mathf.Cos(a)+Vector3.up*Mathf.Sin(a))*radius);}
 Shade(u);yield return null;
 }Restore();Destroy(gameObject);}
 void Restore(){if(!restored&&model!=null)model.localPosition=original;restored=true;}
 void OnDestroy(){Restore();if(material!=null)Destroy(material);if(root!=null)Destroy(root);}
}
