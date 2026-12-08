import {z} from 'zod';
import type {GitTaskStore} from './git-task-store.ts';
import type {TaskAcceptance} from './task-acceptance.ts';

const commit = z.string().regex(/^(?:[a-f0-9]{40}|[a-f0-9]{64})$/);
const assignmentRequest = z.object({approved_ref:commit}).strict();
const integrationRequest = z.object({assignment_id:z.uuid(),proposed_commit:commit}).strict();
const clarification = z.string().refine(value => value.trim() && !value.includes('\0')
  && Buffer.byteLength(value) <= 2048 && Buffer.from(value).toString('utf8') === value);
const answerRequest = z.strictObject({
  assignment_id:z.uuid(),decision_id:z.uuid(),branch_base:commit,answer:clarification,
});

type Integration = {assignment_id:string; proposed_commit:string; integrated_commit:string};

export class BoardAgentAssignment {
  readonly enabled = Boolean(process.env.KDD_BOARD_AGENT_ARGV);

  private readonly store:GitTaskStore;
  private readonly acceptance:TaskAcceptance;

  constructor(store:GitTaskStore, acceptance:TaskAcceptance) {
    this.store = store;
    this.acceptance = acceptance;
  }

  status(id: string) {
    return this.store.agentAssignment('status', id);
  }

  submit(id: string, request: unknown) {
    return this.store.agentAssignment('submit', id, assignmentRequest.parse(request).approved_ref);
  }

  pending() {
    return this.store.pendingDecisions();
  }

  answer(id: string, request: unknown) {
    return this.store.answerAssignment(id,answerRequest.parse(request));
  }

  async integrate(id: string, request: unknown) {
    const {assignment_id, proposed_commit} = integrationRequest.parse(request);
    const merged = await this.store.agentAssignment('integrate', id, assignment_id, proposed_commit) as Integration;
    return {...merged, acceptance:await this.acceptance.start(id,{tested_commit:merged.integrated_commit})};
  }
}
