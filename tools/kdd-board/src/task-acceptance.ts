import {
  BoardGitError, type AcceptanceAttempt, type AcceptanceDispatch, type AcceptanceSnapshot, type GitTaskStore,
} from './git-task-store.ts';

type Start = {tested_commit: string; retry?: boolean};

function stale() {
  return new BoardGitError('TASK_RACE: main changed; refresh before retrying', 409);
}

function invalidReceipt() {
  return new BoardGitError('TASK_EVIDENCE_INVALID: acceptance receipt differs from the request', 409);
}

function attemptView(attempt: AcceptanceAttempt, observedCommit: string) {
  return {...attempt, observed_commit: observedCommit, requires_acceptance: true};
}

function view(id: string, snapshot: AcceptanceSnapshot) {
  const {attempt, closure, observed_commit, requires_acceptance} = snapshot;
  if (closure) {
    const recorded = attempt?.tested_commit === closure.tested_commit &&
      attempt.approved_ref === closure.approved_ref;
    return {...closure, state: 'done', task_id: id, run_id: recorded ? attempt.run_id : closure.closed_commit,
      observed_commit, requires_acceptance: true};
  }
  if (attempt?.state === 'done') throw invalidReceipt();
  if (attempt) return attemptView(attempt, observed_commit);
  return {state: 'idle', task_id: id, tested_commit: observed_commit, approved_ref: snapshot.approved_ref,
    observed_commit, requires_acceptance};
}

export class TaskAcceptance {
  private readonly store: GitTaskStore;

  constructor(store: GitTaskStore) {this.store = store;}

  async recover(): Promise<void> {
    const dispatch = await this.store.recoverAcceptance();
    if (dispatch) this.launch(dispatch);
  }

  async status(id: string) {
    return view(id, await this.store.snapshotAcceptance(id));
  }

  async start(id: string, request: Start) {
    const dispatch = await this.store.submitAcceptance(id, request.tested_commit, request.retry);
    if (dispatch.closed) {
      const snapshot = await this.store.snapshotAcceptance(id);
      if (!snapshot.closure) throw invalidReceipt();
      if (snapshot.closure.tested_commit !== request.tested_commit) throw stale();
      return view(id, snapshot);
    }
    if (!dispatch.attempt) throw invalidReceipt();
    this.launch(dispatch);
    if (dispatch.attempt.state === 'failed') return this.status(id);
    return attemptView(dispatch.attempt, dispatch.attempt.tested_commit);
  }

  private launch(dispatch: AcceptanceDispatch) {
    const {attempt, dispatch_ticket} = dispatch;
    if (!attempt || !dispatch_ticket) return;
    void this.store.finishAcceptance(attempt.task_id, attempt.tested_commit, dispatch_ticket)
      .catch(() => this.store.abandonAcceptance(dispatch_ticket))
      .catch(() => undefined);
  }
}
