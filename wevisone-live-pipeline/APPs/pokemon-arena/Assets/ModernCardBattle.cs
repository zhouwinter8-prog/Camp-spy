using System;

// A controlled four-card rules slice, not a 60-card game engine.
public sealed class ModernCardBattle
{
    public sealed class Fighter
    {
        public bool fire, evolved, evolutionInHand = true;
        public int damage, energy = 2, ownTurn = 2, enteredTurn = 0;
        public bool retreatLocked;
        public string Id => fire ? (evolved ? "me02-012" : "me02-011") : (evolved ? "me01-002" : "me01-001");
        public string Name => fire ? (evolved ? "Charmeleon" : "Charmander") : (evolved ? "Ivysaur" : "Bulbasaur");
        public int MaxHp => evolved ? 110 : 80;
        public int Hp => Math.Max(0, MaxHp - damage);
        public int Cost => fire ? 1 : (evolved ? 2 : 1);
        public int Power => fire ? (evolved ? 40 : 20) : (evolved ? 60 : 10);
        public string Move => fire ? (evolved ? "Steady Firebreathing" : "Live Coal") : (evolved ? "Razor Leaf" : "Bind Down");
        public int RetreatCost => fire ? (!evolved && energy == 0 ? 0 : 2) : (evolved ? 3 : 2);
    }
    public Fighter[] fighters = { new Fighter { fire = true }, new Fighter { fire = false } };
    public int active;
    public bool Finished => fighters[0].Hp == 0 || fighters[1].Hp == 0;
    public string last = "CONTROLLED SETUP: two typed Energy each; evolution cards in hand.";

    public bool Evolve()
    {
        var f = fighters[active];
        if (Finished) { last = "Knockout: reset the controlled test."; return false; }
        if (f.evolved || !f.evolutionInHand || f.ownTurn <= 1 || f.enteredTurn >= f.ownTurn)
        { last = "Evolution rejected: stage / hand / turn condition."; return false; }
        f.evolved = true; f.evolutionInHand = false; f.enteredTurn = f.ownTurn;
        // Evolution preserves damage counters and Energy, but removes attack effects.
        f.retreatLocked = false;
        last = "EVOLUTION: " + f.Name + " | damage counters and Energy retained";
        return true;
    }
    public bool Attack()
    {
        var a = fighters[active]; var d = fighters[1-active];
        if (Finished) { last = "Knockout: reset the controlled test."; return false; }
        if (a.energy < a.Cost) { last = "Attack rejected: insufficient typed Energy."; return false; }
        int dealt = a.Power * (a.fire ? 2 : 1); // Grass target has Fire x2 weakness; no resistance on these cards.
        d.damage += dealt;
        if (!a.fire && !a.evolved && d.Hp > 0) d.retreatLocked = true;
        last = a.Move + " | " + dealt + " damage" + (a.fire ? " (Fire weakness x2)" : "") +
            (!a.fire && !a.evolved ? " | no retreat next turn" : "") + (d.Hp == 0 ? " | KNOCKOUT" : "");
        EndTurn();
        return true;
    }
    public void Pass()
    {
        if (Finished) return;
        last = fighters[active].Name + " ends turn (test harness; no deck draw).";
        EndTurn();
    }
    void EndTurn()
    {
        fighters[active].retreatLocked = false;
        active = 1-active;
        fighters[active].ownTurn++;
    }
}
