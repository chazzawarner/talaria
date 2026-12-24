----------------------------- MODULE Replanning -----------------------------
(* Who may steer, and when, while a lander replans in flight.

   Describes `Executive` in packages/lab/src/talaria_lab/executive.py. Change one and
   revisit the other. Time is counted in control ticks. Each tick has four steps, in the
   order the code takes them: answer, swap, ask, fly.

   The solver is free to do anything: answer at once, answer late, answer with a plan that
   fails its checks, or never answer. It says nothing about physics or numbers. *)
EXTENDS Integers, Sequences

CONSTANTS End,       \* the tick at which every plan ends
          Every,     \* ticks between requests
          Lead,      \* ticks from a request to the start of the plan it asks for
          MinToGo    \* ask for nothing shorter than this

VARIABLES now, step,
          active,    \* the plan being flown
          pending,   \* the request being waited for
          stray,     \* a request given up on, whose answer may still turn up
          queued,    \* a plan accepted and not yet started
          next,      \* when to ask again
          flown,     \* the last command, and the plan it came from
          did        \* what this step did, for comparison with a recorded run

vars == <<now, step, active, pending, stray, queued, next, flown, did>>
None == [start |-> -1, good |-> FALSE]
Nothing == <<"none", -1>>

Init == /\ now = 0 /\ step = "answer"
        /\ active = [start |-> 0, good |-> TRUE]
        /\ pending = None /\ stray = None /\ queued = None
        /\ next = Every /\ flown = [tick |-> -1, start |-> 0, good |-> TRUE]
        /\ did = Nothing

(* The guard on every answer: wanted, still in time, and passed by our own checks. *)
Acceptable(ask, good) == ask = pending /\ ask.start >= now /\ good

Answer == /\ step = "answer" /\ step' = "swap"
          /\ \/ UNCHANGED <<pending, stray, queued>> /\ did' = Nothing
             \/ \E ask \in {pending, stray} \ {None}, good \in BOOLEAN :
                  /\ queued' = IF Acceptable(ask, good)
                               THEN [start |-> ask.start, good |-> good] ELSE queued
                  /\ pending' = IF ask = pending THEN None ELSE pending
                  /\ stray' = IF ask = stray THEN None ELSE stray
                  /\ did' = IF ask # pending THEN Nothing
                            ELSE <<IF Acceptable(ask, good) THEN "accepted" ELSE "refused", ask.start>>
          /\ UNCHANGED <<now, active, next, flown>>

Swap == /\ step = "swap" /\ step' = "ask"
        /\ IF queued # None /\ queued.start <= now
           THEN active' = queued /\ queued' = None /\ did' = <<"started", queued.start>>
                /\ UNCHANGED <<pending, stray>>
           ELSE IF pending # None /\ pending.start <= now
           THEN pending' = None /\ stray' = pending /\ did' = <<"late", pending.start>>
                /\ UNCHANGED <<active, queued>>
           ELSE did' = Nothing /\ UNCHANGED <<active, queued, pending, stray>>
        /\ UNCHANGED <<now, next, flown>>

Ask == /\ step = "ask" /\ step' = "fly"
       /\ IF now >= next /\ pending = None /\ queued = None /\ End - (now + Lead) >= MinToGo
          THEN /\ pending' = [start |-> now + Lead, good |-> FALSE]
               /\ next' = now + Every /\ did' = <<"asked", now + Lead>>
          ELSE UNCHANGED <<pending, next>> /\ did' = Nothing
       /\ UNCHANGED <<now, active, stray, queued, flown>>

Fly == /\ step = "fly" /\ now < End /\ step' = "answer"
       /\ flown' = [tick |-> now, start |-> active.start, good |-> active.good]
       /\ now' = now + 1 /\ did' = Nothing
       /\ UNCHANGED <<active, pending, stray, queued, next>>

Next == Answer \/ Swap \/ Ask \/ Fly
Spec == Init /\ [][Next]_vars

-----------------------------------------------------------------------------
(* What must hold, whatever the solver does. *)

\* No command comes from a plan that has not begun, or outlives its plan.
InTime == flown.start <= flown.tick + (IF flown.tick < 0 THEN 1 ELSE 0) /\ flown.tick < End
\* No command comes from a plan that our checks did not pass.
Checked == flown.good /\ active.good
\* A plan is never started late: it expects to begin from where the lander will be then.
OnTime == (step = "ask" /\ did[1] = "started") => did[2] = now
\* At most one plan waits, and never beside a request.
OneAtATime == ~(queued # None /\ pending # None)
\* An answer that never comes does not stop the next request.
GivesUp == (step = "ask" /\ pending # None) => pending.start > now
\* Every flight reaches its end, even if no answer ever comes: every step counts one on
\* from the last, and there is always another step until the end.
Count == 4 * now + (CASE step = "answer" -> 0 [] step = "swap" -> 1 [] step = "ask" -> 2 [] OTHER -> 3)
Onward == [][Count' = Count + 1]_vars
NeverStuck == now = End \/ ENABLED Next
=============================================================================
