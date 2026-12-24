------------------------------- MODULE Trace -------------------------------
(* Is one recorded run something Replanning allows? `Events` holds what the run says it did,
   as <<tick, what, start of the plan concerned>>. TLC looks for a way through; it reports
   NotFollowed as broken when it finds one. *)
EXTENDS Replanning
CONSTANTS Events, Stop    \* a flight can end before its plan does
VARIABLE seen

TraceInit == Init /\ seen = 0
TraceNext == /\ Next
             /\ IF did'[1] = "none" THEN seen' = seen
                ELSE /\ seen < Len(Events)
                     /\ Events[seen + 1] = <<now, did'[1], did'[2]>>
                     /\ seen' = seen + 1
             \* Nothing recorded for an earlier tick may be left behind.
             /\ seen' < Len(Events) => Events[seen' + 1][1] >= now'
TraceSpec == TraceInit /\ [][TraceNext]_<<vars, seen>>
NotFollowed == ~(now = Stop /\ step = "answer" /\ seen = Len(Events))
=============================================================================
