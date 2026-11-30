using System;
using System.Collections.Generic;
using System.Linq;

// Rules for the finite Espeon/Umbreon Celebration deck pool. No Unity dependency.
namespace CelebrationTcg {
public class Definition {
 public string Id,Name,Kind,Type,From,Weak,Resist; public int Hp,Stage,Retreat;
 public bool Pokemon {get{return Kind=="Pokemon";}} public bool Basic {get{return Pokemon&&Stage==0;}}
 public bool Energy {get{return Kind=="BasicEnergy"||Kind=="SpecialEnergy";}}
 public bool Ex {get{return Name.EndsWith(" ex");}}
 public string[] Moves,Costs;
 public static Definition Make(string id,string name,string kind) {
  var d=new Definition{Id=id,Name=name,Kind=kind=="PokemonTool"?"Tool":kind,Type="",From="",Weak="",Resist="",Moves=new string[0],Costs=new string[0]};
  switch(name){
   case "Eevee":d.Set(70,"C",0,"","F",1,"Quick Attack","CC");break;
   case "Espeon ex":d.Set(260,"P",1,"Eevee","D",1,"Solar Beatdown","PC");d.Resist="F";break;
   case "Umbreon ex":d.Set(270,"D",1,"Eevee","G",2,"Lunatic Claw","DC");break;
   case "Fennekin":d.Set(70,"R",0,"","W",1,"Call for Family|Steady Firebreathing","C|R");break;
   case "Braixen":d.Set(100,"R",1,"Fennekin","W",1,"Flamethrower","RR");break;
   case "Delphox":d.Set(160,"R",2,"Braixen","W",2,"Energized Storm","RR");break;
   case "Kangaskhan":d.Set(130,"C",0,"","F",2,"Rage|Mega Punch","CC|CCC");break;
   case "Victini":d.Set(80,"R",0,"","W",1,"Call for Family|V-Flame","C|RC");break;
   case "Moltres":d.Set(120,"R",0,"","W",1,"Fighting Wings","R");break;
   case "Zacian":d.Set(130,"P",0,"","M",2,"Limit Break","PC");break;
   case "Toxel":d.Set(70,"D",0,"","F",1,"Call for Family|Playful Kick","D|DC");break;
   case "Toxtricity":d.Set(140,"D",1,"Toxel","F",2,"Gentle Slap","DDC");break;
   case "Zeraora":d.Set(110,"L",0,"","F",1,"Rapid Draw|Electrobullet","C|LC");break;
   case "Chi-Yu":d.Set(90,"D",0,"","G",1,"Whirling Envy","D");break;
   case "Yveltal":d.Set(110,"D",0,"","L",0,"Clutch|Dark Feather","D|DDC");d.Resist="F";break;
   case "Emolga":d.Set(70,"L",0,"","F",1,"Minor Errand-Running|Sky Return","C|L");break;
   case "Basic Fire Energy":d.Type="R";break;
   case "Basic Psychic Energy":d.Type="P";break;
   case "Basic Darkness Energy":d.Type="D";break;
   case "Basic Lightning Energy":case "Voltaic Lightning Energy":d.Type="L";break;
  }
  if(kind=="Pokemon"&&d.Hp==0)throw new Exception("Unknown Pokemon: "+id);return d;
 }
 void Set(int hp,string type,int stage,string from,string weak,int retreat,string moves,string costs){Hp=hp;Type=type;Stage=stage;From=from;Weak=weak;Retreat=retreat;Moves=moves.Split('|');Costs=costs.Split('|');}
}
public class Card {public int Uid;public Definition D; public override string ToString(){return D.Name+" #"+Uid;}}
public class Monster {
 public List<Card> Stack=new List<Card>(),Energy=new List<Card>();public Card Tool;public int Damage,Entered,Evolved,AbilityTurn=-1,NoRetreatThrough=-1;
 public Definition D {get{return Stack[Stack.Count-1].D;}} public int Hp {get{return D.Hp-Damage;}}
 public IEnumerable<Card> Cards {get{return Stack.Concat(Energy).Concat(Tool==null?new Card[0]:new[]{Tool});}}
 public override string ToString(){return D.Name+" "+Hp+"/"+D.Hp+" HP ["+string.Join("",Energy.Select(e=>e.D.Type))+ "]";}
}
public class Player {
 public List<Card> Deck=new List<Card>(),Hand=new List<Card>(),Discard=new List<Card>(),Prizes=new List<Card>();
 public List<Monster> Bench=new List<Monster>();public Monster Active;public int Turns,Mulligans;public bool Attached,Supported,Retreated;
 public IEnumerable<Monster> All {get{return (Active==null?new Monster[0]:new[]{Active}).Concat(Bench);}}
}
public class ActionOption {public string Label,Tag;public Action Run;public ActionOption(string l,string t,Action a){Label=l;Tag=t;Run=a;}}
public class Game {
 public Player[] P={new Player(),new Player()};public int Current,Turn,Winner=-1,First,DecisionOwner;public bool Finished,SettingUp=true;
 public string Prompt="",Last="",Event="";public List<string> Log=new List<string>();public List<ActionOption> Options=new List<ActionOption>();
 readonly Random rng;int uid;int prizeGoal=6; bool choosing; public int Revision;
 public Game(IEnumerable<Definition> a,IEnumerable<Definition> b,int seed=1){rng=new Random(seed);int i=0;foreach(var deck in new[]{a,b}){P[i].Deck=deck.Select(d=>new Card{Uid=++uid,D=d}).ToList();if(P[i].Deck.Count!=60)throw new Exception("Exactly 60 cards required");Deal(i++);}Current=rng.Next(2);DecisionOwner=Current;Choose("Coin winner P"+(Current+1)+": choose turn order",new[]{new ActionOption("Go first","order",()=>Setup(0,Current)),new ActionOption("Go second","order",()=>Setup(0,1-Current))});}
 void Say(string s){Last=s;Log.Add("T"+Turn+" "+s);Revision++;}
 void Shuffle(List<Card> x){for(int i=x.Count-1;i>0;i--){int j=rng.Next(i+1);var c=x[i];x[i]=x[j];x[j]=c;}}
 void Deal(int i){var p=P[i];do{p.Deck.AddRange(p.Hand);p.Hand.Clear();Shuffle(p.Deck);Draw(i,7);if(p.Hand.Any(c=>c.D.Basic))break;p.Mulligans++;}while(true);Say("P"+(i+1)+" mulligans: "+p.Mulligans);}
 void Setup(int side,int first){First=first;if(side==2){Bonus(0);return;}DecisionOwner=side;Choose("P"+(side+1)+": choose opening Active",P[side].Hand.Where(c=>c.D.Basic).Select(c=>new ActionOption(c.ToString(),"active",()=>{P[side].Hand.Remove(c);P[side].Active=NewMonster(c);SetupBench(side);})));}
 Monster NewMonster(Card c){var m=new Monster{Entered=Turn,Evolved=Turn};m.Stack.Add(c);return m;}
 void SetupBench(int side){DecisionOwner=side;var p=P[side];var opts=p.Hand.Where(c=>c.D.Basic).Select(c=>new ActionOption("Bench "+c,"bench",()=>{p.Hand.Remove(c);p.Bench.Add(NewMonster(c));SetupBench(side);})).ToList();if(p.Bench.Count==5)opts.Clear();opts.Add(new ActionOption("Ready / set Prizes","ready",()=>{p.Prizes.AddRange(p.Deck.Take(prizeGoal));p.Deck.RemoveRange(0,prizeGoal);Setup(side+1,First);}));Choose("P"+(side+1)+": optional opening Bench",opts);}
 void Bonus(int side){if(side==2){SettingUp=false;Current=First;Begin();return;}int n=Math.Max(0,P[1-side].Mulligans-P[side].Mulligans);DecisionOwner=side;Choose("P"+(side+1)+": opponent mulligan bonus",Enumerable.Range(0,n+1).Select(k=>new ActionOption("Draw "+k+" bonus cards","bonus",()=>{Draw(side,k);BonusBench(side);})));}
 void BonusBench(int side){DecisionOwner=side;var p=P[side];var opts=p.Hand.Where(c=>c.D.Basic).Select(c=>new ActionOption("Bench "+c,"bench",()=>{p.Hand.Remove(c);p.Bench.Add(NewMonster(c));BonusBench(side);})).ToList();if(p.Bench.Count==5)opts.Clear();opts.Add(new ActionOption("Finish mulligan bonus setup","ready",()=>Bonus(side+1)));Choose("P"+(side+1)+": optional Bench after bonus draw",opts);}
 void Draw(int side,int count){var p=P[side];for(int j=0;j<count&&p.Deck.Count>0;j++){p.Hand.Add(p.Deck[0]);p.Deck.RemoveAt(0);}}
 void Begin(){if(Finished)return;Turn++;var p=P[Current];p.Turns++;p.Attached=p.Supported=p.Retreated=false;DecisionOwner=Current;Say("P"+(Current+1)+" turn "+p.Turns);if(p.Deck.Count==0){Win(1-Current,"opponent cannot draw at turn start");return;}Draw(Current,1);Normal();}
 public void Execute(int index){if(index<0||index>=Options.Count)throw new ArgumentOutOfRangeException();var a=Options[index];Options=new List<ActionOption>();Event="";Say("P"+(DecisionOwner+1)+": "+a.Label);a.Run();Audit();}
 void Choose(string prompt,IEnumerable<ActionOption> choices){choosing=true;Prompt=prompt;Options=choices.ToList();if(Options.Count==0)throw new Exception("Empty decision: "+prompt);Revision++;}
 void SelectCards(string prompt,int owner,List<Card> source,Func<Card,bool> filter,int max,bool optional,Action<List<Card>> done){DecisionOwner=owner;var picked=new List<Card>();Action next=null;next=()=>{var opts=source.Where(c=>filter(c)&&!picked.Contains(c)).Select(c=>new ActionOption(source==P[owner].Prizes?"Face-down Prize "+(source.IndexOf(c)+1):c.ToString(),"select",()=>{picked.Add(c);if(picked.Count==max)done(picked);else next();})).ToList();if(optional||opts.Count==0)opts.Add(new ActionOption("Confirm ("+picked.Count+")","confirm",()=>done(picked)));Choose(prompt+" ["+picked.Count+"/"+max+"]",opts);};next();}
 void Target(string prompt,int owner,IEnumerable<Monster> candidates,Action<Monster> done){DecisionOwner=owner;Choose(prompt,candidates.Select(m=>new ActionOption(m.ToString(),"target",()=>done(m))));}
 public bool CanPay(Monster m,string cost){var pool=m.Energy.Select(e=>e.D.Type).ToList();foreach(char c in cost.Where(c=>c!='C')){if(!pool.Remove(c.ToString()))return false;}return pool.Count>=cost.Count(c=>c=='C');}
 void Normal(){if(Finished)return;choosing=false;DecisionOwner=Current;Prompt="P"+(Current+1)+": play cards, use abilities, attack or end turn";Options=new List<ActionOption>();var p=P[Current];
 foreach(var c0 in p.Hand.ToArray()){var c=c0;var d=c.D;
  if(d.Basic&&p.Bench.Count<5)Add("Bench "+c,"bench",()=>{p.Hand.Remove(c);p.Bench.Add(NewMonster(c));Normal();});
  if(d.Pokemon&&d.Stage>0&&p.Turns>1)foreach(var m0 in p.All.Where(m=>m.D.Name==d.From&&m.Entered<Turn&&m.Evolved<Turn)){var m=m0;Add("Evolve "+m.D.Name+" -> "+d.Name,"evolve",()=>Evolve(c,m));}
  if(d.Energy&&!p.Attached)foreach(var m0 in p.All){var m=m0;Add("Attach "+d.Name+" -> "+m.D.Name,"attach",()=>{p.Hand.Remove(c);m.Energy.Add(c);p.Attached=true;Normal();});}
  if(d.Kind=="Tool")foreach(var m0 in p.All.Where(m=>m.Tool==null)){var m=m0;Add("Air Balloon -> "+m.D.Name,"tool",()=>{p.Hand.Remove(c);m.Tool=c;Normal();});}
  if((d.Kind=="Supporter"||d.Kind=="Item")&&TrainerLegal(c))Add("Play "+c,"trainer",()=>Trainer(c));
 }
 foreach(var m0 in p.All.Where(m=>m.AbilityTurn!=Turn)){var m=m0;
  if(m.D.Name=="Delphox"&&p.Hand.Any(c=>c.D.Kind=="BasicEnergy"&&c.D.Type=="R")&&p.Hand.Count-1<7&&p.Deck.Count>0)Add("Flaring Magic / "+m.D.Name,"ability",()=>SelectCards("Discard 1 Basic Fire Energy",Current,p.Hand,c=>c.D.Kind=="BasicEnergy"&&c.D.Type=="R",1,false,cs=>{Move(cs,p.Hand,p.Discard);m.AbilityTurn=Turn;Draw(Current,7-p.Hand.Count);Normal();}));
  if(m.D.Name=="Toxtricity"&&p.Bench.Any(x=>x.D.Type=="D")&&p.Deck.Count>0)Add("Sinister Surge / "+m.D.Name,"ability",()=>{m.AbilityTurn=Turn;Target("Attach from deck to a Darkness Bench",Current,p.Bench.Where(x=>x.D.Type=="D"),t=>SelectCards("Find Basic Darkness Energy",Current,p.Deck,c=>c.D.Kind=="BasicEnergy"&&c.D.Type=="D",1,true,cs=>{Move(cs,p.Deck,t.Energy);Shuffle(p.Deck);if(cs.Count>0)t.Damage+=20;Resolve(()=>Normal());}));});
 }
 if(p.Active!=null){var m=p.Active;if(!(Current==First&&p.Turns==1))for(int k=0;k<m.D.Moves.Length;k++){int n=k;if(CanPay(m,m.D.Costs[k]))Add("Attack: "+m.D.Moves[k],"attack",()=>Attack(n));}
 int cost=Math.Max(0,m.D.Retreat-(m.Tool==null?0:2));if(!p.Retreated&&m.NoRetreatThrough<Turn&&m.Energy.Count>=cost&&p.Bench.Count>0)Add("Retreat (discard "+cost+" Energy)","retreat",()=>Target("Choose new Active",Current,p.Bench,t=>{Action finish=()=>{p.Retreated=true;Swap(Current,t);Normal();};if(cost==0)finish();else SelectCards("Pay retreat cost",Current,m.Energy,c=>true,cost,false,cs=>{if(cs.Count!=cost)throw new Exception("Retreat cost incomplete");Move(cs,m.Energy,p.Discard);finish();});}));}
 Add("End turn","end",End);Revision++;
 }
 void Add(string label,string tag,Action run){Options.Add(new ActionOption(label,tag,run));}
 void Evolve(Card c,Monster m){P[Current].Hand.Remove(c);m.Stack.Add(c);m.Evolved=Turn;m.NoRetreatThrough=-1;Event="evolve";Say("Evolution: "+m.D.Name);Normal();}
 void Move(IEnumerable<Card> cards,List<Card> from,List<Card> to){foreach(var c in cards.ToArray()){if(!from.Remove(c))throw new Exception("Missing card");to.Add(c);}}
 bool TrainerLegal(Card c){var p=P[Current];if(c.D.Kind=="Supporter"&&(p.Supported||(Current==First&&p.Turns==1)))return false;switch(c.D.Name){
 case "Ultra Ball":return p.Hand.Count>=3&&p.Deck.Count>0;
 case "Iris's Fighting Spirit":return p.Hand.Count>=2&&p.Hand.Count-2<6&&p.Deck.Count>0;
 case "Switch":return p.Bench.Count>0;
 case "Boss's Orders":return P[1-Current].Bench.Count>0;
 case "Rare Candy":return p.Turns>1&&p.All.Any(m=>m.D.Name=="Fennekin"&&m.Entered<Turn&&m.Evolved<Turn)&&p.Hand.Any(x=>x.D.Name=="Delphox");
 case "Rosa's Encouragement":return p.Prizes.Count>P[1-Current].Prizes.Count&&p.All.Any(m=>m.D.Stage==2)&&p.Discard.Any(x=>x.D.Kind=="BasicEnergy");
 case "Night Stretcher":return p.Discard.Any(x=>x.D.Pokemon||x.D.Kind=="BasicEnergy");
 case "Buddy-Buddy Poffin":return p.Bench.Count<5&&p.Deck.Count>0;
 case "Lillie's Determination":return p.Hand.Count>1||p.Deck.Count>0;
 default:return p.Deck.Count>0;
 }}
 void Trainer(Card card){var p=P[Current];p.Hand.Remove(card);p.Discard.Add(card);if(card.D.Kind=="Supporter")p.Supported=true;string n=card.D.Name;
 Action done=()=>Normal();Action<List<Card>> hand=cs=>{Move(cs,p.Deck,p.Hand);Shuffle(p.Deck);Normal();};
 switch(n){
 case "Lillie's Determination":p.Deck.AddRange(p.Hand);p.Hand.Clear();Shuffle(p.Deck);Draw(Current,p.Prizes.Count==6?8:6);Normal();break;
 case "Iris's Fighting Spirit":SelectCards("Discard another card",Current,p.Hand,c=>true,1,false,cs=>{Move(cs,p.Hand,p.Discard);Draw(Current,6-p.Hand.Count);Normal();});break;
 case "Boss's Orders":Target("Opponent Bench -> Active",Current,P[1-Current].Bench,m=>{Swap(1-Current,m);Normal();});break;
 case "Switch":Target("Your Bench -> Active",Current,p.Bench,m=>{Swap(Current,m);Normal();});break;
 case "Air Balloon":throw new Exception("Tool must attach directly");
 case "Ultra Ball":SelectCards("Discard 2 other cards",Current,p.Hand,c=>true,2,false,cs=>{if(cs.Count!=2)throw new Exception("Ultra Ball requires 2");Move(cs,p.Hand,p.Discard);SelectCards("Search Pokemon",Current,p.Deck,c=>c.D.Pokemon,1,true,hand);});break;
 case "Poke Pad":SelectCards("Search Pokemon without Rule Box",Current,p.Deck,c=>c.D.Pokemon&&!c.D.Ex,1,true,hand);break;
 case "Buddy-Buddy Poffin":SelectCards("Bench up to 2 Basics with <=70 HP",Current,p.Deck,c=>c.D.Basic&&c.D.Hp<=70,Math.Min(2,5-p.Bench.Count),true,cs=>{foreach(var c in cs){p.Deck.Remove(c);p.Bench.Add(NewMonster(c));}Shuffle(p.Deck);Normal();});break;
 case "Night Stretcher":SelectCards("Recover Pokemon / Basic Energy",Current,p.Discard,c=>c.D.Pokemon||c.D.Kind=="BasicEnergy",1,false,cs=>{Move(cs,p.Discard,p.Hand);Normal();});break;
 case "Pokegear 3.0":var top=p.Deck.Take(7).ToList();SelectCards("Top 7: choose a Supporter",Current,top,c=>c.D.Kind=="Supporter",1,true,hand);break;
 case "Rare Candy":Target("Rare Candy: choose eligible Fennekin",Current,p.All.Where(m=>m.D.Name=="Fennekin"&&m.Entered<Turn&&m.Evolved<Turn),m=>SelectCards("Choose Delphox",Current,p.Hand,c=>c.D.Name=="Delphox",1,false,cs=>Evolve(cs[0],m)));break;
 case "Rosa's Encouragement":Target("Choose Stage 2",Current,p.All.Where(m=>m.D.Stage==2),m=>SelectCards("Attach up to 2 discarded Basic Energy",Current,p.Discard,c=>c.D.Kind=="BasicEnergy",2,true,cs=>{Move(cs,p.Discard,m.Energy);Normal();}));break;
 case "Dawn":SearchStages(new[]{0,1,2},0,done);break;
 case "Hilda":SelectCards("Search Evolution Pokemon",Current,p.Deck,c=>c.D.Pokemon&&c.D.Stage>0,1,true,cs=>{Move(cs,p.Deck,p.Hand);SelectCards("Search Energy (including special)",Current,p.Deck,c=>c.D.Energy,1,true,hand);});break;
 case "Brock's Scouting":Choose("Brock: choose search mode",new[]{new ActionOption("Up to 2 Basic Pokemon","mode",()=>SelectCards("Search Basics",Current,p.Deck,c=>c.D.Basic,2,true,hand)),new ActionOption("1 Evolution Pokemon","mode",()=>SelectCards("Search Evolution",Current,p.Deck,c=>c.D.Pokemon&&c.D.Stage>0,1,true,hand))});break;
 default:throw new Exception("Unsupported Trainer: "+n);
 }}
 void SearchStages(int[] stages,int i,Action done){var p=P[Current];if(i==stages.Length){Shuffle(p.Deck);done();return;}SelectCards("Dawn: search Stage "+stages[i],Current,p.Deck,c=>c.D.Pokemon&&c.D.Stage==stages[i],1,true,cs=>{Move(cs,p.Deck,p.Hand);SearchStages(stages,i+1,done);});}
 void Swap(int side,Monster m){var p=P[side];p.Bench.Remove(m);if(p.Active!=null){p.Active.NoRetreatThrough=-1;p.Bench.Add(p.Active);}p.Active=m;}
 void Attack(int index){var p=P[Current];var a=p.Active;var b=P[1-Current].Active;string move=a.D.Moves[index];Event="attack";int damage=0;Action after=()=>Resolve(End);
 switch(move){
 case "Call for Family":if(p.Bench.Count==5){after();return;}SelectCards("Call for Family: up to 2 Basics",Current,p.Deck,c=>c.D.Basic,Math.Min(2,5-p.Bench.Count),true,cs=>{foreach(var c in cs){p.Deck.Remove(c);p.Bench.Add(NewMonster(c));}Shuffle(p.Deck);after();});return;
 case "Minor Errand-Running":SelectCards("Search up to 2 Basic Energy",Current,p.Deck,c=>c.D.Kind=="BasicEnergy",2,true,cs=>{Move(cs,p.Deck,p.Hand);Shuffle(p.Deck);after();});return;
 case "Quick Attack":bool heads=rng.Next(2)==1;damage=heads?40:20;Say("Quick Attack coin: "+(heads?"heads":"tails"));break;
 case "Solar Beatdown":damage=p.All.Count()*30;break;
 case "Lunatic Claw":damage=b.Damage>0?240:100;break;
 case "Steady Firebreathing":damage=10;break;
 case "Flamethrower":damage=80;after=()=>SelectCards("Flamethrower: discard 1 attached Energy",Current,a.Energy,c=>true,1,false,cs=>{Move(cs,a.Energy,p.Discard);Resolve(End);});break;
 case "Energized Storm":damage=P.Sum(x=>x.All.Sum(m=>m.Energy.Count))*30;break;
 case "Rage":damage=20+a.Damage;break;
 case "Mega Punch":damage=100;break;
 case "V-Flame":damage=50;break;
 case "Fighting Wings":damage=b.D.Ex?110:20;break;
 case "Limit Break":damage=P[1-Current].Prizes.Count<=3?140:50;break;
 case "Playful Kick":damage=20;break;
 case "Gentle Slap":damage=100;break;
 case "Whirling Envy":damage=a.Damage>=20?110:20;break;
 case "Clutch":damage=20;b.NoRetreatThrough=Turn+1;break;
 case "Dark Feather":damage=110;break;
 case "Rapid Draw":damage=20;Draw(Current,1);break;
 case "Electrobullet":damage=50;if(P[1-Current].Bench.Count>0)after=()=>Target("Electrobullet: 20 damage to opponent Bench",Current,P[1-Current].Bench,m=>{m.Damage+=20;Resolve(End);});break;
 case "Sky Return":damage=30;after=()=>{p.Hand.AddRange(a.Cards);p.Active=null;Resolve(End);};break;
 default:throw new Exception("Unknown attack");
 }
 if(a.D.Type=="L")damage+=20*a.Energy.Count(c=>c.D.Kind=="SpecialEnergy");
 if(move!="Whirling Envy"&&b.D.Weak==a.D.Type)damage*=2;
 if(b.D.Resist==a.D.Type)damage=Math.Max(0,damage-30);
 b.Damage+=damage;Say(a.D.Name+" / "+move+" -> "+b.D.Name+": "+damage+" damage");after();
 }
 void Resolve(Action done){var awards=new int[2];for(int side=0;side<2;side++){var p=P[side];foreach(var m in p.All.ToArray().Where(m=>m.Hp<=0)){awards[1-side]+=m.D.Ex?2:1;p.Discard.AddRange(m.Cards);if(p.Active==m)p.Active=null;else p.Bench.Remove(m);Say("KO: "+m.D.Name);Event="ko";}}TakePrizes(0,awards,()=>{if(Finished)return;int[] score={WinConditions(0),WinConditions(1)};if(score[0]>0||score[1]>0){if(score[0]==score[1]){SuddenDeath();return;}int w=score[0]>score[1]?0:1;Win(w,P[w].Prizes.Count==0?"all Prize cards taken":"opponent has no Pokemon in play");return;}Promote(0,done);});}
 int WinConditions(int side){return (P[side].Prizes.Count==0?1:0)+(P[1-side].All.Any()?0:1);}
 void SuddenDeath(){Say("Tied win conditions: Sudden Death, 1 Prize each");prizeGoal=1;for(int s=0;s<2;s++){var old=P[s];var cards=old.Deck.Concat(old.Hand).Concat(old.Discard).Concat(old.Prizes).Concat(old.All.SelectMany(m=>m.Cards)).ToList();P[s]=new Player();P[s].Deck=cards;Deal(s);}SettingUp=true;Turn=0;Current=rng.Next(2);DecisionOwner=Current;Choose("Sudden Death coin winner: choose turn order",new[]{new ActionOption("Go first","order",()=>Setup(0,Current)),new ActionOption("Go second","order",()=>Setup(0,1-Current))});}
 void TakePrizes(int side,int[] awards,Action done){if(side==2){done();return;}int count=Math.Min(awards[side],P[side].Prizes.Count);if(count==0){TakePrizes(side+1,awards,done);return;}SelectCards("P"+(side+1)+": choose face-down Prize",side,P[side].Prizes,c=>true,count,false,cs=>{if(cs.Count!=count)throw new Exception("Must take awarded Prizes");Move(cs,P[side].Prizes,P[side].Hand);TakePrizes(side+1,awards,done);});for(int i=0;i<Options.Count;i++)if(Options[i].Tag=="select")Options[i].Label="Face-down Prize "+(i+1);}
 void Promote(int side,Action done){if(side==2){DecisionOwner=Current;done();return;}int owner=(Current+side)%2;if(P[owner].Active!=null){Promote(side+1,done);return;}Target("P"+(owner+1)+": promote new Active",owner,P[owner].Bench,m=>{Swap(owner,m);Promote(side+1,done);});}
 void End(){if(Finished)return;foreach(var m in P[Current].All)if(m.NoRetreatThrough<=Turn)m.NoRetreatThrough=-1;Current=1-Current;Begin();}
 void Win(int side,string reason){Winner=side;Finished=true;Prompt="P"+(side+1)+" WINS: "+reason;Say(Prompt);Options.Clear();Revision++;}
 public void Audit(){var all=new List<Card>();foreach(var p in P){all.AddRange(p.Deck);all.AddRange(p.Hand);all.AddRange(p.Discard);all.AddRange(p.Prizes);foreach(var m in p.All)all.AddRange(m.Cards);if(p.Bench.Count>5)throw new Exception("Bench overflow");}if(all.Count!=120||all.Select(c=>c.Uid).Distinct().Count()!=120)throw new Exception("Card conservation violated: "+all.Count);}
 public int AutoChoice(){// A deterministic legal demonstrator, not a competitive opponent.
  if(choosing){int ready=Options.FindIndex(o=>o.Tag=="ready");if(ready>=0){int bench=Options.FindIndex(o=>o.Tag=="bench");return bench>=0?bench:ready;}int select=Options.FindIndex(o=>o.Tag=="select");if(select>=0)return select;return 0;}
  var p=P[Current];int n=Options.FindIndex(o=>o.Tag=="evolve");if(n>=0)return n;n=Options.FindIndex(o=>o.Tag=="bench");if(n>=0)return n;
  n=Options.FindIndex(o=>o.Tag=="attach"&&o.Label.EndsWith("-> "+p.Active.D.Name)&& (o.Label.Contains(EnergyName(p.Active.D.Type))||p.Active.Energy.Count<2));if(n>=0)return n;
  n=Options.FindIndex(o=>o.Tag=="ability");if(n>=0)return n;n=Options.FindLastIndex(o=>o.Tag=="attack");if(n>=0)return n;
  n=Options.FindIndex(o=>o.Tag=="trainer"&&!o.Label.Contains("Boss's")&&!o.Label.Contains("Switch")&&!o.Label.Contains("Rosa"));return n>=0?n:Options.FindIndex(o=>o.Tag=="end");
 }
 string EnergyName(string type){switch(type){case "R":return "Fire";case "P":return "Psychic";case "D":return "Darkness";case "L":return "Lightning";default:return "Energy";}}
}
}
