// English and Simplified Chinese descriptions of each coordination pattern.
export const coordinationRows = [
  {
    id: "tool:dsh-superagent",
    pattern: ["One ticket per unit of repository work","按仓库工单执行"],
    cells: [
      ["An authorized request or a team rule can open a ticket. The main session assesses work inferred from events.","有权限的请求或团队规则可触发接单。对事件中发现的潜在任务，由主会话评估。"],
      ["The ticket owns a worker session and directory. In-scope follow-ups return to that worker.","每张工单有独立的会话和工作目录，范围内的追问回到该工单。"],
      ["A human retry reuses the workspace. A ready fix with an open pull request waits for review.","人工重试沿用原工作目录。修复已就绪且拉取请求仍开放时，等待审阅。"],
    ],
    evidence: [
      "https://github.com/deepseek-ai/dsh-superagent-prototype/blob/8c32a9dc5d72c033816c6a8110b37f40cf94fba4/README.md#L7-L9",
      "https://github.com/deepseek-ai/dsh-superagent-prototype/blob/8c32a9dc5d72c033816c6a8110b37f40cf94fba4/docs/007-architecture.md#L209-L215",
      "https://github.com/deepseek-ai/dsh-superagent-prototype/blob/8c32a9dc5d72c033816c6a8110b37f40cf94fba4/docs/007-architecture.md#L69-L73",
      "https://github.com/deepseek-ai/dsh-superagent-prototype/blob/8c32a9dc5d72c033816c6a8110b37f40cf94fba4/docs/007-architecture.md#L197-L201",
      "https://github.com/deepseek-ai/dsh-superagent-prototype/blob/8c32a9dc5d72c033816c6a8110b37f40cf94fba4/docs/003-execution.md#L108-L114",
      "https://github.com/deepseek-ai/dsh-superagent-prototype/blob/8c32a9dc5d72c033816c6a8110b37f40cf94fba4/docs/003-execution.md#L135-L143",
      "https://github.com/deepseek-ai/dsh-superagent-prototype/blob/8c32a9dc5d72c033816c6a8110b37f40cf94fba4/docs/003-execution.md#L92-L106",
    ],
  },
  {
    id: "tool:aionui",
    pattern: ["Leader and parallel teammates","负责人带队并行分工"],
    cells: [
      ["A leader splits the request and assigns subtasks to teammates.","负责人把请求拆成子任务，交给队员并行执行。"],
      ["Teammates share a project folder and exchange results through a mailbox and task board.","队员共用项目目录，通过团队邮箱交换结果，并在看板记录任务。"],
      ["Teammates send back progress and results. The leader tracks the work and combines their contributions.","队员回报进度和结果，由负责人跟踪任务并汇总各方产出。"],
    ],
    evidence: [
      "https://github.com/iOfficeAI/AionUi/blob/e108b6b56b1a6eb99a00904878d0582f657b2908/readme.md#L178-L189",
    ],
  },
  {
    id: "tool:antigravity-swarm",
    pattern: ["Coordinator, parallel workers and verifier","协调者、并行执行者与验证者"],
    cells: [
      ["The coordinator divides the work and gives each worker a brief with its boundaries.","协调者把工作拆开，在任务说明里为每个执行者划定范围。"],
      ["Workers have their own conversations and post assignments, questions and results on a shared board.","执行者各有自己的会话，在共享看板上交接任务、提问和回报。"],
      ["A verifier checks diffs and tests, then sends a fault back to the worker who made the change.","验证者检查改动和测试，发现问题后交回编写该改动的执行者修正。"],
    ],
    evidence: [
      "https://antigravity.google/docs/swarm#how-it-works",
    ],
  },
  {
    id: "tool:codeg",
    pattern: ["Delegation within a conversation","对话内委派子任务"],
    cells: [
      ["The lead specifies a self-contained task and chooses another agent to run it.","主智能体写清可独立完成的子任务，并指定执行者。"],
      ["The worker starts a fresh conversation in the working folder. Its instructions must carry the context it needs.","执行者在当前工作目录开启新会话，所需背景要写进任务说明。"],
      ["The answer goes back to the lead, which can combine it with other answers or delegate again.","结果交回主智能体，由它汇总或继续委派。"],
    ],
    evidence: [
      "https://docs.codeg.app/guide/multi-agent#how-delegation-works",
    ],
  },
  {
    id: "tool:multica",
    pattern: ["Issue dependencies and workflow stages","按工单依赖和流程阶段调度"],
    cells: [
      ["An agent-assigned issue waits for unfinished blockers. Eligible issues outside the backlog start when those blockers clear.","分派给智能体的工单如有未完成的前置任务，会先等待。前置任务解除后，已移出待办池且符合条件的工单自动启动。"],
      ["Discussion and earlier results travel with the issue as it moves to the next assignee.","工单进入下一阶段时，接手者能看到已有的讨论和结果。"],
      ["A configured review step can send rejected work to an earlier stage for revision.","审阅步骤可配置退回路径，把未获认可的工作送回先前阶段返工。"],
    ],
    evidence: [
      "https://multica.ai/docs/issues#blockers-and-waiting-work",
      "https://multica.ai/docs/workflows",
      "https://multica.ai/docs/workflows#create-a-workflow",
    ],
  },
  {
    id: "tool:pigbun-partner",
    pattern: ["Persistent goal-based workstream","围绕目标持续推进的工作流"],
    cells: [
      ["A user supplies a goal and the partner opens a workstream for it.","用户给出目标，助手据此建立一条持续工作流。"],
      ["The workstream keeps context and continues outside the chat. The public guide leaves its internal scheduler unspecified.","工作流保留上下文，可在聊天之外推进。公开资料尚不足以核实内部调度。"],
      ["The workstream calls the user back when it needs a decision, access or approval.","需要决定、访问权限或批准时，工作流请用户回来处理。"],
    ],
    evidence: [
      "https://github.com/PigBun-AI/pigbun-partner-community/blob/eb60b4779541af8596942faa28147a91a2c8acb3/README.md#L41-L49",
      "https://github.com/PigBun-AI/pigbun-partner-community/blob/eb60b4779541af8596942faa28147a91a2c8acb3/README.md#L147-L149",
    ],
  },
];
