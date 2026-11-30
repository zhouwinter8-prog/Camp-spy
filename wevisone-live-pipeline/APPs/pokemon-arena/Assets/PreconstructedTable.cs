using System;
using System.Collections.Generic;
using System.Linq;
using System.IO;
using UnityEngine;

// Deck identities use expansion + collector number; species only selects artwork.
public class PreconstructedTable : MonoBehaviour
{
    [Serializable] public class Card { public string quantity,name,set,number,category,regulation_mark; public string Id => set+":"+number; }
    [Serializable] public class Deck { public string id,name; public Card[] cards; public int totalCards; }
    public GameObject[] models;
    public string[] species;
    public Transform[] activeSlots,benchSlots;
    void Start(){ValidateModels();gameObject.AddComponent<CelebrationMatchView>().table=this;}
    void ValidateModels(){File.WriteAllText("Temp/Preconstructed.models.json","["+string.Join(",",models.Select((m,i)=>"{\"species\":\""+species[i]+"\",\"renderers\":"+m.GetComponentsInChildren<Renderer>(true).Length+",\"meshes\":"+m.GetComponentsInChildren<SkinnedMeshRenderer>(true).Count(r=>r.sharedMesh!=null)+"}"))+"]");}
    void Update(){string p="Temp/Preconstructed.command";if(!File.Exists(p))return;string cmd=File.ReadAllText(p).Trim();File.Delete(p);if(cmd=="setup")GetComponent<CelebrationMatchView>().ResetMatch();}
    public GameObject Spawn(string name,Transform slot,int side,float height)
    {
        string key=name.Replace(" ex","");int i=Array.IndexOf(species,key);if(i<0)return null;
        var root=new GameObject(name);root.transform.position=slot.position;
        var model=Instantiate(models[i],root.transform);model.transform.localPosition=Vector3.zero;
        // Imported species face +Z: near side faces the far Active slot.
        model.transform.localRotation=Quaternion.Euler(0,side==0?0:180,0);
        var rs=model.GetComponentsInChildren<Renderer>();if(rs.Length==0)return root;
        var b=rs[0].bounds;foreach(var r in rs)b.Encapsulate(r.bounds);
        float scale=height/Mathf.Max(b.size.y,.01f);model.transform.localScale*=scale;
        model.transform.position+=new Vector3(slot.position.x-b.center.x,slot.position.y-b.min.y,slot.position.z-b.center.z)*scale;
        var anim=model.GetComponentInChildren<Animator>();if(anim!=null)anim.applyRootMotion=false;return root;
    }
}
