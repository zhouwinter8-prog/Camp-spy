using UnityEngine;
using System.Collections;

public class ModernBattlePreview : MonoBehaviour
{
    public GameObject[] forms; // Charmander, Charmeleon, Bulbasaur, Ivysaur.
    public Transform[] actors;
    public TextMesh heading, left, right, status, controls;
    public Material effectMaterial;
    public ModernCardBattle battle = new ModernCardBattle();
    bool busy, autoplay;
    string commandPath;
    Vector3[] origin;
    public bool IsBusy => busy || autoplay;

    public void PerformAction(string cmd)
    {
        if(cmd=="reset") { ResetPreview(); return; }
        if(busy || autoplay)return;
        if(cmd=="attack")StartCoroutine(Attack());
        else if(cmd=="evolve")StartCoroutine(Evolution());
        else if(cmd=="pass"){battle.Pass();Refresh();}
        else if(cmd=="demo")StartCoroutine(Demo());
    }

    void Start()
    {
        commandPath = System.IO.Path.GetFullPath(System.IO.Path.Combine(Application.dataPath,"../Temp/ModernPreview.command"));
        origin = new[] { actors[0].position, actors[1].position };
        Refresh();
    }
    void Update()
    {
        if (!busy && !autoplay)
        {
            for (int i=0;i<2;i++) actors[i].position = origin[i] + Vector3.up * (.035f * Mathf.Sin(Time.time*2.2f+i));
            if (Input.GetKeyDown(KeyCode.A)) StartCoroutine(Attack());
            if (Input.GetKeyDown(KeyCode.E)) StartCoroutine(Evolution());
            if (Input.GetKeyDown(KeyCode.N)) { battle.Pass(); Refresh(); }
        }
        if (Input.GetKeyDown(KeyCode.R)) ResetPreview();
        if (Input.GetKeyDown(KeyCode.Space) && !busy && !autoplay) StartCoroutine(Demo());
        if (System.IO.File.Exists(commandPath))
        {
            string cmd;
            try { cmd = System.IO.File.ReadAllText(commandPath).Trim(); System.IO.File.Delete(commandPath); }
            catch (System.IO.IOException) { return; } // Writer may still hold the command file; retry next frame.
            PerformAction(cmd);
        }
    }
    public bool ApplyRecognizedCard(string id, out string message, bool simulated=false)
    {
        if(IsBusy){message="Animation or demo in progress; try again when it ends.";return false;}
        if(id=="me02-011" || id=="me01-001")
        {
            int side=id=="me02-011"?0:1;
            if(battle.fighters[side].evolved){message="Already evolved; reset to start a new setup.";return false;}
            // The board is still a preset rules slice: scanning confirms the displayed Basic.
            battle.last=(simulated?"SIMULATED CARD SCAN: ":"CAMERA CARD SCAN: ")+battle.fighters[side].Name;
            Refresh();message=battle.last;return true;
        }
        if(id=="me02-012" || id=="me01-002")
        {
            int side=id=="me02-012"?0:1;
            if(battle.active!=side){message="Evolution rejected: this is the other player's turn.";return false;}
            if(battle.Finished || battle.fighters[side].evolved || !battle.fighters[side].evolutionInHand || battle.fighters[side].ownTurn<=1 || battle.fighters[side].enteredTurn>=battle.fighters[side].ownTurn)
            {message="Evolution rejected: stage / hand / turn condition.";return false;}
            StartCoroutine(Evolution());message="Recognized evolution accepted.";return true;
        }
        message="Unsupported card.";return false;
    }
    public void ResetPreview()
    {
        StopAllCoroutines();
        foreach (var fx in GameObject.FindGameObjectsWithTag("Respawn")) Destroy(fx);
        busy=false; autoplay=false; battle=new ModernCardBattle();
        PhoneCardInput.LastCard="";PhoneCardInput.Source="";PhoneCardInput.Status="CAMERA: WAITING FOR A CARD";
        for(int i=0;i<2;i++) { actors[i].position=origin[i]; actors[i].localScale=Vector3.one; }
        Refresh();
    }
    void Refresh()
    {
        for(int i=0;i<4;i++) forms[i].SetActive(battle.fighters[i/2].evolved == (i%2==1));
        left.text = Summary(0); right.text = Summary(1);
        heading.text = battle.Finished ? "KNOCKOUT / RULES SLICE" : "TURN: " + battle.fighters[battle.active].Name.ToUpperInvariant();
        status.text = battle.last.Replace(" | ","\n");
        controls.text = "A ATTACK   E EVOLVE   N END TURN\nSPACE DEMO   R RESET  /  PRESET ENERGY + HAND";
        SaveState();
    }
    string Summary(int i)
    {
        var f=battle.fighters[i];
        return f.Name.ToUpperInvariant()+"  "+f.Hp+"/"+f.MaxHp+" HP\n"+f.Id+" / I / "+f.energy+" "+(f.fire?"FIRE":"GRASS")+"\n"+
            f.Move+"  "+f.Power+"\n"+(f.retreatLocked?"RETREAT BLOCKED":"RETREAT COST "+f.RetreatCost);
    }
    void SaveState()
    {
        string folder=System.IO.Path.GetDirectoryName(commandPath);
        if (!System.IO.Directory.Exists(folder)) return;
        System.IO.File.WriteAllText(System.IO.Path.Combine(folder,"ModernPreview.state.json"),
            "{\"active\":"+battle.active+",\"fireHp\":"+battle.fighters[0].Hp+",\"grassHp\":"+battle.fighters[1].Hp+
            ",\"fireEvolved\":"+battle.fighters[0].evolved.ToString().ToLowerInvariant()+",\"grassEvolved\":"+battle.fighters[1].evolved.ToString().ToLowerInvariant()+",\"finished\":"+battle.Finished.ToString().ToLowerInvariant()+"}");
    }
    GameObject Fx(string name, Vector3 p, Vector3 scale)
    {
        var g=GameObject.CreatePrimitive(PrimitiveType.Sphere);g.name=name;g.tag="Respawn";
        Destroy(g.GetComponent<Collider>());g.transform.position=p;g.transform.localScale=scale;
        g.GetComponent<Renderer>().sharedMaterial=effectMaterial;return g;
    }
    IEnumerator Attack()
    {
        int from=battle.active, to=1-from; var f=battle.fighters[from];
        string move=f.Move; bool fire=f.fire; bool leaves=f.evolved && !fire;
        if (!battle.Attack()) { Refresh(); yield break; }
        busy=true; Refresh(); heading.text=move.ToUpperInvariant();
        Vector3 start=origin[from]+new Vector3(0,1.5f,-.3f), end=origin[to]+Vector3.up*1.2f;
        var projectiles=new GameObject[fire?7:6];
        for(int i=0;i<projectiles.Length;i++) projectiles[i]=Fx(fire?"Fire pulse":(leaves?"Razor leaf":"Binding vine"),start,fire?Vector3.one*.32f:new Vector3(.10f,.12f,.58f));
        for(float t=0;t<1.35f;t+=Time.deltaTime)
        {
            float q=t/1.35f;
            actors[from].position=origin[from]+(end-start).normalized*(Mathf.Sin(q*Mathf.PI)*.35f);
            for(int i=0;i<projectiles.Length;i++)
            {
                float u=Mathf.Clamp01(q*1.5f-i*.07f);
                projectiles[i].transform.position=Vector3.Lerp(start,end,u)+new Vector3(0,Mathf.Sin(u*Mathf.PI)*(.35f+i*.05f),Mathf.Sin(u*14+i)*.12f);
                projectiles[i].transform.Rotate(100*Time.deltaTime,180*Time.deltaTime,0);
            }
            yield return null;
        }
        foreach(var g in projectiles) Destroy(g);
        for(float t=0;t<.6f;t+=Time.deltaTime) { actors[to].position=origin[to]+Vector3.right*(Mathf.Sin(t*48)*.10f*(1-t/.6f)); yield return null; }
        for(int i=0;i<2;i++) actors[i].position=origin[i];
        if (battle.fighters[to].Hp==0) actors[to].localScale=Vector3.one*.55f;
        busy=false; Refresh();
    }
    IEnumerator Evolution()
    {
        int who=battle.active;
        if(!battle.Evolve()) { Refresh(); yield break; }
        busy=true; heading.text="EVOLUTION / "+battle.fighters[who].Name.ToUpperInvariant();
        var motes=new GameObject[12];
        for(int i=0;i<12;i++) motes[i]=Fx("Evolution light",origin[who],Vector3.one*.13f);
        for(float t=0;t<2.0f;t+=Time.deltaTime)
        {
            for(int i=0;i<12;i++)
            {
                float a=i*Mathf.PI/6+t*4;
                motes[i].transform.position=origin[who]+new Vector3(Mathf.Cos(a)*1.0f,(t*1.8f+i*.12f)%3,Mathf.Sin(a)*1.0f);
            }
            if(t>.95f) for(int j=0;j<4;j++) forms[j].SetActive(battle.fighters[j/2].evolved == (j%2==1));
            yield return null;
        }
        foreach(var m in motes) Destroy(m);
        busy=false; Refresh();
    }
    IEnumerator Demo()
    {
        // This is a deterministic preset board, not simulated recognition or a legal deck setup.
        autoplay=true;
        battle=new ModernCardBattle(); for(int i=0;i<2;i++) actors[i].localScale=Vector3.one; Refresh();
        yield return new WaitForSecondsRealtime(2);
        yield return Attack(); // Live Coal: 20 x 2 = 40.
        yield return new WaitForSecondsRealtime(2);
        yield return Attack(); // Bind Down: 10, retreat lock.
        yield return new WaitForSecondsRealtime(2);
        yield return Evolution(); // Charmander evolves, keeps 10 damage, clears lock.
        yield return new WaitForSecondsRealtime(2);
        battle.Pass(); Refresh();
        yield return Evolution(); // Ivysaur keeps 40 damage.
        yield return new WaitForSecondsRealtime(2);
        yield return Attack(); // Razor Leaf: 60.
        yield return new WaitForSecondsRealtime(2);
        yield return Attack(); // Firebreathing: 40 x 2, Ivysaur knocked out.
        autoplay=false;
    }
}
