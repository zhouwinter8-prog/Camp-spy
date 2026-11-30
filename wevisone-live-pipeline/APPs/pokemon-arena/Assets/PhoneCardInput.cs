using System;
using System.IO;
using UnityEngine;

// Local server validates recognition and sends one confirmed event at a time.
public class PhoneCardInput : MonoBehaviour
{
    [Serializable] public class Request { public string id, kind, value, source; public long createdMs; }
    [Serializable] public class Reply { public string id, message; public bool accepted; }
    [Serializable] public class Heartbeat { public long time; public bool busy; public string lastCard, message; }
    public static string LastCard="", Status="CAMERA: WAITING FOR A CARD", Source="";
    string folder;
    string lastRequest;
    ModernBattlePreview preview;
    float nextPoll;
    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    static void Install()
    {
        if(FindObjectOfType<ModernBattlePreview>()!=null && FindObjectOfType<PhoneCardInput>()==null)
            new GameObject("Phone card input").AddComponent<PhoneCardInput>();
    }
    void Start()
    {
        preview=FindObjectOfType<ModernBattlePreview>();
        folder=Path.GetFullPath(Path.Combine(Application.dataPath,"../Temp/PhoneCardBridge"));
        Directory.CreateDirectory(folder);
        string replyPath=Path.Combine(folder,"reply.json");
        if(File.Exists(replyPath))
            try{lastRequest=JsonUtility.FromJson<Reply>(File.ReadAllText(replyPath)).id;}catch(Exception){ }
    }
    void Update()
    {
        if(preview==null)return;
        if(Input.GetKeyDown(KeyCode.Alpha1))SimulateScan("me02-011");
        if(Input.GetKeyDown(KeyCode.Alpha2))SimulateScan("me01-001");
        if(Input.GetKeyDown(KeyCode.Alpha3))SimulateScan("me02-012");
        if(Input.GetKeyDown(KeyCode.Alpha4))SimulateScan("me01-002");
        if(Time.realtimeSinceStartup<nextPoll)return;
        nextPoll=Time.realtimeSinceStartup+.25f;
        try
        {
            string path=Path.Combine(folder,"request.json");
            if(File.Exists(path))
            {
                var request=JsonUtility.FromJson<Request>(File.ReadAllText(path));
                if(request!=null && request.id==lastRequest){File.Delete(path);return;}
                bool accepted=false;string message="Invalid request.";
                if(request!=null && !string.IsNullOrEmpty(request.id))
                {
                    long age=DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()-request.createdMs;
                    if(age<0 || age>15000)message="Request expired; retry from phone.";
                    else if(request.kind=="card")
                    {
                        accepted=ApplyCard(request.value,request.source=="simulated",out message);
                    }
                    else if(request.kind=="action")
                    {
                        bool known=request.value=="attack" || request.value=="evolve" || request.value=="pass" || request.value=="reset" || request.value=="demo";
                        if(!known)message="Unknown action.";
                        else if(preview.IsBusy && request.value!="reset")message="Animation or demo in progress.";
                        else
                        {
                            preview.PerformAction(request.value);
                            accepted=true;message=preview.battle.last;
                            if(request.value=="reset"){LastCard="";Source="";}
                        }
                    }
                }
                Status=message;
                Atomic("reply.json",JsonUtility.ToJson(new Reply{id=request==null?"":request.id,accepted=accepted,message=message}));
                lastRequest=request==null?"":request.id;
                File.Delete(path);
            }
            Atomic("heartbeat.json",JsonUtility.ToJson(new Heartbeat{time=DateTimeOffset.UtcNow.ToUnixTimeMilliseconds(),busy=preview.IsBusy,lastCard=LastCard,message=Status}));
        }
        catch(IOException) { } // Retry transient sharing violations next frame.
        catch(Exception e) { Status="PHONE INPUT ERROR: "+e.Message;Debug.LogWarning(Status); }
    }
    bool ApplyCard(string card,bool simulated,out string message)
    {
        bool accepted=preview.ApplyRecognizedCard(card,out message,simulated);
        if(accepted){LastCard=card;Source=simulated?"SIMULATED SCAN":"CAMERA SCAN";message=Source+": "+message;}
        return accepted;
    }
    public void SimulateScan(string card)
    {
        if(preview==null)return;
        string message;
        bool accepted=ApplyCard(card,true,out message);
        Status=message;
        if(!accepted)preview.battle.last="SCAN REJECTED: "+message;
    }
    void Atomic(string file,string value)
    {
        string target=Path.Combine(folder,file),temp=target+".tmp";
        File.WriteAllText(temp,value);
        if(File.Exists(target))File.Replace(temp,target,null);else File.Move(temp,target);
    }
}
