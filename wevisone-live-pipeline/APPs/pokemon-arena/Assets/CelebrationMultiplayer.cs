using System;
using System.IO;
using System.Linq;
using CelebrationTcg;
using UnityEngine;

// File transport only. All decisions are validated and executed on Unity's main thread.
public class CelebrationMultiplayer : MonoBehaviour
{
    [Serializable] public class CardInfo { public int uid; public string id,name,kind; }
    [Serializable] public class MonsterInfo { public string name; public int hp,maxHp; public CardInfo[] energy; public string tool; }
    [Serializable] public class PlayerInfo { public int handCount,deckCount,prizeCount; public MonsterInfo active; public MonsterInfo[] bench; public CardInfo[] discard; }
    [Serializable] public class OptionInfo { public int index; public string label,tag; }
    [Serializable] public class Snapshot {
        public string session,prompt; public int revision,turn,owner,winner,player; public bool finished;
        public long time; public PlayerInfo[] players; public CardInfo[] hand; public OptionInfo[] options;
    }
    [Serializable] public class Request { public string id,session; public int player,revision,index; public long created; }
    [Serializable] public class Reply { public string id,message; public bool ok; }
    CelebrationMatchView view;
    string folder;
    float next;
    public void Initialize(CelebrationMatchView owner) {
        view=owner; folder=Path.GetFullPath("Temp/Multiplayer");Directory.CreateDirectory(folder);
        view.SetMultiplayer(File.Exists(Path.Combine(folder,"enabled")));
    }
    void Update() {
        if(view==null||view.game==null)return;
        bool enabled=File.Exists(Path.Combine(folder,"enabled"));
        if(view.Multiplayer!=enabled)view.SetMultiplayer(enabled);
        if(!enabled)return;
        var requestPath=Path.Combine(folder,"request.json");
        if(File.Exists(requestPath)) {
            Request request=null;
            string requestText;
            // A transient Windows file lock must not discard a player's action.
            // Consume the file before executing, so a read/delete retry cannot execute twice.
            try {
                using(var stream=new FileStream(requestPath,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete))
                using(var reader=new StreamReader(stream))requestText=reader.ReadToEnd();
                File.Delete(requestPath);
            } catch(IOException) { return; }
            try {
                request=JsonUtility.FromJson<Request>(requestText);
                bool fresh=request!=null&&Math.Abs(DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()-request.created)<10000;
                bool ok=fresh&&view.TryRemote(request.session,request.revision,request.player,request.index);
                Atomic("reply.json",JsonUtility.ToJson(new Reply{id=request==null?"":request.id,ok=ok,message=ok?"操作已执行":"操作已过期或当前不由你决策，请刷新后重试"}));
                next=0;
            } catch(Exception e) {
                Atomic("reply.json",JsonUtility.ToJson(new Reply{id=request==null?"":request.id,ok=false,message="操作未完成，请重新连接"}));
                Debug.LogException(e);
            }
        }
        if(Time.unscaledTime<next)return; next=Time.unscaledTime+.3f;
        for(int player=-1;player<2;player++)Atomic(player<0?"public.json":"player"+player+".json",JsonUtility.ToJson(Build(player)));
    }
    static CardInfo Card(Card c){return new CardInfo{uid=c.Uid,id=c.D.Id,name=c.D.Name,kind=c.D.Kind};}
    static MonsterInfo Monster(Monster m){return m==null?null:new MonsterInfo{name=m.D.Name,hp=m.Hp,maxHp=m.D.Hp,energy=m.Energy.Select(Card).ToArray(),tool=m.Tool==null?"":m.Tool.D.Name};}
    static MonsterInfo HiddenMonster(Monster m){return m==null?null:new MonsterInfo{name="Face-down",energy=new CardInfo[0],tool=""};}
    Snapshot Build(int side) {
        var g=view.game;bool own=side==g.DecisionOwner&&!g.Finished;
        return new Snapshot{session=view.MatchSession,revision=g.Revision,turn=g.Turn,owner=g.DecisionOwner,winner=g.Winner,player=side,finished=g.Finished,time=DateTimeOffset.UtcNow.ToUnixTimeMilliseconds(),prompt=own?g.Prompt:view.PublicPrompt,
            players=g.P.Select((p,i)=>new PlayerInfo{handCount=p.Hand.Count,deckCount=p.Deck.Count,prizeCount=p.Prizes.Count,active=g.SettingUp&&i!=side?HiddenMonster(p.Active):Monster(p.Active),bench=p.Bench.Select(m=>g.SettingUp&&i!=side?HiddenMonster(m):Monster(m)).ToArray(),discard=p.Discard.Select(Card).ToArray()}).ToArray(),
            hand=side<0?new CardInfo[0]:g.P[side].Hand.Select(Card).ToArray(),
            options=own?g.Options.Select((o,i)=>new OptionInfo{index=i,label=o.Label,tag=o.Tag}).ToArray():new OptionInfo[0]};
    }
    void Atomic(string file,string text){var path=Path.Combine(folder,file);try{File.WriteAllText(path+".tmp",text);if(File.Exists(path))File.Replace(path+".tmp",path,null);else File.Move(path+".tmp",path);}catch(IOException){next=0;}}
}
