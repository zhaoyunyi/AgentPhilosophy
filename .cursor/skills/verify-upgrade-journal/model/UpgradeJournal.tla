---- MODULE UpgradeJournal ----
\* Model of src/agentphilosophy/upgrade_journal.py:
\* project_lock, apply_transaction write/verify/restore, rollback, restore preflight.
\* One journaled file (AGENTS.md) and one file the journal never names (user.txt).

VARIABLES lock, status, agents, user, beforeSnap, afterSnap, prevAgents

Contents == {"before", "after", "edited"}
Statuses == {"none", "pending", "applied", "rolled_back", "failed_recovered", "recovery_required"}

journalVars == <<lock, status, agents, user, beforeSnap, afterSnap>>
vars == <<lock, status, agents, user, beforeSnap, afterSnap, prevAgents>>

TypeOK ==
    /\ lock \in BOOLEAN
    /\ status \in Statuses
    /\ agents \in Contents
    /\ user = "edited"
    /\ beforeSnap \in Contents
    /\ afterSnap = "after"
    /\ prevAgents \in Contents

Init ==
    /\ lock = FALSE
    /\ status = "none"
    /\ agents = "before"
    /\ user = "edited"
    /\ beforeSnap = "before"
    /\ afterSnap = "after"
    /\ prevAgents = "before"

\* restore() preflight: current != after AND NOT (partial AND current == before) => conflict
RestoreAllowed(partial) ==
    \/ agents = afterSnap
    \/ (partial /\ agents = beforeSnap)

\* apply_transaction under project_lock: write receipt status pending
StartUpgrade ==
    /\ lock = FALSE
    /\ status = "none"
    /\ agents = "before"
    /\ lock' = TRUE
    /\ status' = "pending"
    /\ beforeSnap' = agents
    /\ UNCHANGED <<agents, user, afterSnap>>

\* write loop; refused when snapshot(path) != entry["before"]
WriteAfter ==
    /\ lock = TRUE
    /\ status = "pending"
    /\ agents = beforeSnap
    /\ agents' = afterSnap
    /\ UNCHANGED <<lock, status, user, beforeSnap, afterSnap>>

\* verify() succeeds; receipt status applied
CommitApplied ==
    /\ lock = TRUE
    /\ status = "pending"
    /\ agents = afterSnap
    /\ lock' = FALSE
    /\ status' = "applied"
    /\ UNCHANGED <<agents, user, beforeSnap, afterSnap>>

\* verify fails; restore(..., partial=True) succeeds
FailRecover ==
    /\ lock = TRUE
    /\ status = "pending"
    /\ RestoreAllowed(TRUE)
    /\ lock' = FALSE
    /\ status' = "failed_recovered"
    /\ agents' = beforeSnap
    /\ UNCHANGED <<user, beforeSnap, afterSnap>>

\* restore preflight fails; receipt recovery_required
FailCannotRestore ==
    /\ lock = TRUE
    /\ status = "pending"
    /\ ~RestoreAllowed(TRUE)
    /\ lock' = FALSE
    /\ status' = "recovery_required"
    /\ UNCHANGED <<agents, user, beforeSnap, afterSnap>>

\* process exits; flock released; receipt still pending
CrashRelease ==
    /\ lock = TRUE
    /\ status = "pending"
    /\ lock' = FALSE
    /\ UNCHANGED <<status, agents, user, beforeSnap, afterSnap>>

\* rollback() of applied journal; partial=False so current must equal after
RollbackApplied ==
    /\ lock = FALSE
    /\ status = "applied"
    /\ RestoreAllowed(FALSE)
    /\ status' = "rolled_back"
    /\ agents' = beforeSnap
    /\ UNCHANGED <<lock, user, beforeSnap, afterSnap>>

\* rollback() of pending journal after crash; partial=True
RollbackPending ==
    /\ lock = FALSE
    /\ status = "pending"
    /\ RestoreAllowed(TRUE)
    /\ status' = "rolled_back"
    /\ agents' = beforeSnap
    /\ UNCHANGED <<lock, user, beforeSnap, afterSnap>>

\* user edits the journaled file after or during the upgrade
UserEditAgents ==
    /\ agents' = "edited"
    /\ UNCHANGED <<lock, status, user, beforeSnap, afterSnap>>

Done ==
    /\ lock = FALSE
    /\ status \in {"none", "applied", "rolled_back", "failed_recovered", "recovery_required"}
    /\ UNCHANGED journalVars

JournalNext ==
    \/ StartUpgrade
    \/ WriteAfter
    \/ CommitApplied
    \/ FailRecover
    \/ FailCannotRestore
    \/ CrashRelease
    \/ RollbackApplied
    \/ RollbackPending
    \/ UserEditAgents
    \/ Done

Next == JournalNext /\ prevAgents' = agents

Spec == Init /\ [][Next]_vars

\* restore/rollback never overwrite a later edit of a journaled file
NoClobberEdit == prevAgents = "edited" => agents = "edited"

\* journal entries never include user.txt
UserUntouched == user = "edited"

\* the OS lock is only held while apply_transaction is in progress
LockMeansPending == lock => status = "pending"

====
