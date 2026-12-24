----------------------------- MODULE Replanning -----------------------------
(* Which plan may steer when guidance changes its mind in flight.

   Describes `Executive` in packages/lab/src/talaria_lab/executive.py. Change one and
   revisit the other. Time is counted in control ticks. Each tick has three steps, in the
   order the code takes them: offer, swap, fly.

   When to plan again is guidance's business, so nothing is assumed about it. At any tick it may
   offer nothing, or any plan at all: already begun, never reached, longer or shorter than the last,
   or one that breaks a limit. What holds here holds for every algorithm. It says nothing about
   physics or numbers. *)
EXTENDS Integers, Sequences

CONSTANTS End,          \* the last tick any plan reaches
          First,        \* the tick at which the first plan ends
          Offered(_)    \* the plans guidance might offer at a tick

VARIABLES now, step,
          active,    \* the plan being flown
          queued,    \* a plan accepted and not yet started
          flown,     \* the last command, and the plan it came from
          did        \* what this step did, for comparison with a recorded run

vars == <<now, step, active, queued, flown, did>>
None == [start |-> -1, end |-> -1, good |-> FALSE]
Nothing == <<"none", -1, -1>>
AnyPlan(t) == {p \in [start : 0..End, end : 1..End, good : BOOLEAN] : p.start < p.end}

Init == /\ now = 0 /\ step = "offer"
        /\ active = [start |-> 0, end |-> First, good |-> TRUE]
        /\ queued = None /\ did = Nothing
        /\ flown = [tick |-> 0, plan |-> active]

Acceptable(p) == /\ p.good
                 /\ p.start >= now
                 /\ p.start < active.end

Offer == /\ step = "offer" /\ now < active.end /\ step' = "swap"
         /\ \/ UNCHANGED queued /\ did' = Nothing
            \/ \E p \in Offered(now) :
                 /\ queued' = IF Acceptable(p) THEN p ELSE queued
                 /\ did' = <<IF Acceptable(p) THEN "accepted" ELSE "refused", p.start, p.end>>
         /\ UNCHANGED <<now, active, flown>>

Swap == /\ step = "swap" /\ step' = "fly"
        /\ IF queued # None /\ queued.start <= now
           THEN active' = queued /\ queued' = None /\ did' = <<"started", queued.start, queued.end>>
           ELSE did' = Nothing /\ UNCHANGED <<active, queued>>
        /\ UNCHANGED <<now, flown>>

Fly == /\ step = "fly" /\ step' = "offer"
       /\ flown' = [tick |-> now, plan |-> active]
       /\ now' = now + 1 /\ did' = Nothing
       /\ UNCHANGED <<active, queued>>

Next == Offer \/ Swap \/ Fly
Spec == Init /\ [][Next]_vars

-----------------------------------------------------------------------------
(* What must hold, whatever guidance does. *)

\* No command comes from a plan that has not begun, or that has ended.
InTime == flown.plan.start <= flown.tick /\ flown.tick < flown.plan.end
\* No command comes from a plan that our checks did not pass.
Checked == flown.plan.good /\ active.good
\* A plan starts exactly when it says, since it expects to begin from where the craft is then.
OnTime == (step = "fly" /\ did[1] = "started") => did[2] = now
\* A plan that waits will get its turn: the one being flown lasts until then.
NoGap == queued # None => queued.start < active.end
\* A plan whose moment has come does not go on waiting.
NotForgotten == (step = "fly" /\ queued # None) => queued.start > now
\* There is always another step until the plan being flown has ended.
NeverStuck == ENABLED Next \/ (step = "offer" /\ now >= active.end)
=============================================================================
