export const title = "Upgrade journal";

export const state = (v) => ({
  Journal: ({
    none: "no journal",
    pending: "upgrade pending",
    applied: "upgrade applied",
    rolled_back: "rolled back",
    failed_recovered: "failed, restored",
    recovery_required: "recovery required",
  })[v.status],
  File: ({
    before: "AGENTS.md at snapshot",
    after: "AGENTS.md at upgrade result",
    edited: "AGENTS.md has a later edit",
  })[v.agents],
  Lock: v.lock ? "lock held" : "lock free",
});

export const step = (action) =>
  ({
    StartUpgrade: "upgrade starts and records a snapshot",
    WriteAfter: "upgrade writes the new file",
    CommitApplied: "upgrade verifies and records applied",
    FailRecover: "upgrade fails and restores the snapshot",
    FailCannotRestore: "upgrade fails and cannot restore a later edit",
    CrashRelease: "the upgrading process exits",
    RollbackApplied: "rollback restores the snapshot",
    RollbackPending: "rollback restores an interrupted upgrade",
    UserEditAgents: "the user edits AGENTS.md",
    Done: "nothing more happens",
  })[action];

export const group = (v) =>
  v.agents === "edited" ? "later edit" : v.status === "applied" ? "applied" : "in flight";

export const colors = {
  "later edit": "orange",
  applied: "blue",
  "in flight": "teal",
};
