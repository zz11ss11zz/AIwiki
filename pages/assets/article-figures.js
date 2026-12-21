const paper = 'https://arxiv.org/html/1706.03762v7';
const t3Guide = 'https://github.com/pingdotgg/t3code/blob/main/docs/user/thread-sidebar.md#inspect-agent-work';
const aionGuide = 'https://github.com/iOfficeAI/AionUi#team-mode--coordinated-multi-agent-collaboration';
const codegGuide = 'https://docs.codeg.app/guide/multi-agent';

// Each localized figure supplies its heading, attribution, alt text, and reading steps.
export const ARTICLE_FIGURES = new Map([
  ['tool:google-antigravity', {
    id: 'browser-settings',
    image: 'https://antigravity.google/assets/image/docs/browser/browser-settings.png',
    source: 'https://antigravity.google/docs/browser#configure-browser-settings',
    en: ['Browser settings', 'Google Antigravity documentation', 'Antigravity settings showing the built-in browser and Browser Subagent permissions.', [
      ['Locate browser permissions', 'Open Settings, then Browser. The Browser Subagent section controls which sites the agent can operate.'],
    ]],
    zh: ['浏览器设置原图', 'Google Antigravity 官方文档', 'Antigravity 的设置页，显示内置浏览器与浏览器子智能体的权限选项。', [
      ['找到网页操作权限', '进入设置里的 Browser 页面。在 Browser Subagent 一栏，可以查看哪些网站允许智能体操作。'],
    ]],
  }],
  ['tool:google-flow', {
    id: 'flow-interface',
    image: 'https://i.ytimg.com/vi/oKjDeMtBZ4g/maxres2.jpg',
    source: 'https://www.youtube.com/watch?v=oKjDeMtBZ4g',
    en: ['Flow interface', 'Still from Google’s official Flow tutorial', 'Flow project showing a prompt composer over a grid of clips.', [
      ['Find the composer', 'The still shows where the prompt goes. Use the live Video settings to check the current output count and model.'],
    ]],
    zh: ['Flow 界面', 'Google 官方 Flow 教程静帧', 'Flow 项目的片段网格和提示词输入框。', [
      ['找到提示词输入框', '原图用来定位输入区。当前的模型和输出数，以你打开项目后的 Video 设置为准。'],
    ]],
  }],
  ['tool:tripo3d', {
    id: 'tripo-batch-interface',
    image: 'https://tripo-cdn.holymolly.ai/blog/6/4/64c25cb4-6e58-4e8f-8af7-a3fdf98da748.png',
    source: 'https://www.tripo3d.ai/blog/how-to-keep-consistent-when-generating-multiple-models-with-ai',
    en: ['Tripo Studio batch interface', 'Tripo’s official batch generation example', 'Tripo Studio workspace with reference images, generation settings and a Generate button.', [
      ['Locate tools and results', 'The official example shows where Tripo places references and generated assets. Button labels may differ in the current version.'],
    ]],
    zh: ['Tripo Studio 批量界面', 'Tripo 官方批量生成示例', 'Tripo Studio 工作区展示参考图、生成设置和 Generate 按钮。', [
      ['对照输入与结果的位置', '原图用来找参考图和生成结果。按钮名称以当前界面为准。'],
    ]],
  }],
  ['architecture:transformer', {
    id: 'original-figure', image: `${paper}/Figures/ModalNet-21.png`, source: `${paper}#S3.F1`, paper: true,
    en: ['Original architecture figure', 'Original paper, Figure 1, Vaswani et al.', 'The original Transformer with encoder blocks on the left and decoder blocks on the right.', [
      ['Trace the input to the decoder', 'Follow the encoder output on the left to the middle attention layer on the decoder side. The decoder can use the encoded input at that layer.'],
    ]],
    zh: ['论文架构原图', '论文图 1，Vaswani 等', '原始 Transformer 架构，编码器在左，解码器在右。', [
      ['追踪输入如何到达解码器', '沿着左侧编码器堆栈的输出箭头找到右侧解码器中间的注意力层。解码器在这一层读取编码后的输入。'],
    ]],
  }],
  ['concept:attention', {
    id: 'original-figure', image: `${paper}/Figures/ModalNet-19.png`, source: `${paper}#S3.F2`, paper: true,
    en: ['Original attention figure', 'Original paper, Figure 2 (left), Vaswani et al.', 'Scaled dot-product attention with Q and K entering the score calculation and V entering the last matrix multiplication.', [
      ['Trace Q, K, and V', 'Follow Q and K into the score calculation and then through softmax. The last multiplication applies those weights to V.'],
    ]],
    zh: ['论文注意力原图', '论文图 2 左图，Vaswani 等', '缩放点积注意力。查询 Q 与键 K 进入分数计算，值 V 进入最后一次矩阵乘法。', [
      ['追踪查询、键和值', '先沿 Q 与 K 找到分数计算与 softmax，再看最后一次矩阵乘法如何将权重用于 V。'],
    ]],
  }],
  ['tool:aionui', {
    id: 'desktop-walkthrough', source: aionGuide,
    demo: 'https://github.com/iOfficeAI/AionUi/blob/main/resources/AionUi_team.gif',
    en: ['Team Mode walkthrough', 'AionUi official Team Mode documentation', '', [
      ['Follow the leader and teammates', 'A leader splits the request and gathers results. Look for the teammates who carry out the pieces of work.'],
      ['Follow shared progress', 'Teammates exchange updates in an asynchronous mailbox and use a shared task board. They share a working folder.'],
    ]],
    zh: ['团队模式操作演示', 'AionUi 官方团队模式文档', '', [
      ['看负责人如何分工', '负责人拆分请求并汇总结果。留意哪些工作由不同队友负责。'],
      ['看团队如何跟进进度', '队友通过异步邮箱交换消息，在共享任务看板上跟进工作，并使用同一个工作文件夹。'],
    ]],
  }],
  ['tool:codeg', {
    id: 'desktop-walkthrough', image: 'https://docs.codeg.app/images/collaboration-light.png', source: codegGuide,
    en: ['Delegation walkthrough', 'Codeg official collaboration guide', 'Codeg showing a lead agent delegating tasks to agents of other types.', [
      ['Give the worker enough context', 'Describe the goal and relevant files in the handoff. The worker starts a fresh session in the working folder with the task description.'],
      ['Open the separate worker session', 'Inspect the delegated conversation when needed. The lead collects the worker’s result and continues the main task.'],
    ]],
    zh: ['委派操作演示', 'Codeg 官方多智能体协作指南', 'Codeg 工作区展示主智能体把任务交给不同类型的子智能体。', [
      ['交代工作者所需的上下文', '委派时写明目标与相关文件。工作者在指定工作文件夹中开启独立会话，并从任务描述开始。'],
      ['查看独立工作者会话', '需要时打开被委派的会话。主智能体收集工作者结果后继续主任务。'],
    ]],
  }],
  ['tool:t3-code', {
    id: 'desktop-walkthrough', image: 'https://t3.codes/_astro/app-desktop.BHuzLVLF.webp', source: 'https://t3.codes/', guide: t3Guide, size: [2880, 1800],
    en: ['Desktop walkthrough', 'T3 Tools official screenshot', 'T3 Code desktop showing a parent conversation with Claude, Codex, Muse, and Gemini subagent activity.', [
      ['Start in the parent thread', 'The central conversation shows the parent task, adding expiring share links. For a review, give the parent agent a focused question to delegate.'],
      ['Follow the delegated work', 'The subagent card in the center shows four agents working. The Lineage panel on the right lists their tasks. You can also open Agents to check progress.'],
      ['Inspect a result beside the parent', 'Select a subagent from Agents or its conversation card to open its thread in the right panel. Handle requests for input or approval in the parent thread.'],
    ]],
    zh: ['桌面操作演示', 'T3 Tools 官方截图', 'T3 Code 桌面版主会话及 Claude、Codex、Muse 和 Gemini 子智能体的工作状态。', [
      ['在主会话交代任务', '中央会话展示主任务，即添加会过期的分享链接。需要委派审阅时，可给主智能体一个范围明确的问题。'],
      ['跟进被委派的工作', '中央任务卡显示四个子智能体正在工作，右侧的 Lineage 列出它们的任务。也可以打开 Agents 面板查看进度。'],
      ['在主会话旁查看结果', '从 Agents 或会话里的任务卡选中子智能体，即可在右侧打开子会话。需要输入或批准时，回到主会话处理。'],
    ]],
  }],
]);

export const TOOL_COMPARISON = [
  ['tool:cindy', 'https://github.com/makecindy/cindy#keep-your-favorite-agents-get-a-better-way-to-work',
    ['You want to start from a conversation, iterate on a draft, or resume the same task from another device. For example, ask an agent to revise a setup guide and refine the draft in follow-up turns.', 'Start or reopen a session, choose a supported agent such as Claude Code, Codex, or Pi, and give it the task. A session can also coordinate several agents when needed.', 'Review progress and files in the session. Resume it from another connected computer or phone.'],
    ['适合直接从会话开工、来回修改草稿，或换设备接着做同一任务。例如请智能体修订配置指南，再在后续对话里打磨草稿。', '新建或打开会话，选用 Claude Code、Codex、Pi 等受支持的智能体，再交代任务。需要时可在会话内协调多个智能体。', '在会话里查看进度和文件，也可从另一台已连接的电脑或手机接续。']],
  ['tool:pigbun-partner', 'https://github.com/PigBun-AI/pigbun-partner-community#how-pigbun-works',
    ['You want to hand off a goal with several steps and check in at decision points. For the setup guide revision, give PigBun the target configuration and ask it to track the checks and prepare a draft.', 'Describe the goal in chat. PigBun creates a workstream that retains context and continues separately from the chat using local tools.', 'Check progress and blockers in the browser workbench. PigBun asks you to step in when it needs a decision, access, or approval.'],
    ['适合把多步骤的目标交出去，在需要决策时再介入。修订配置指南时，可以交代目标配置，请 PigBun 跟进核对并准备草稿。', '先在聊天里交代目标。PigBun 会创建一条工作流，保留上下文，并调用本地工具独立于聊天继续推进。', '在浏览器工作台查看进度和阻塞。需要你决策、提供访问权限或批准时，PigBun 会请你介入。']],
  ['tool:multica', 'https://github.com/multica-ai/multica#what-is-multica',
    ['Your team needs a shared issue queue, clear ownership, and a human review step. For example, assign the same setup guide revision to an agent and have a teammate review the diff.', 'Create an issue with the expected result and assign it to an agent. The agent picks it up on a connected machine and hands the result back for review.', 'Follow progress, blockers, execution logs, and the result on the same issue. A teammate can review the diff and decide what ships.'],
    ['适合团队用共享工单管理待办，明确谁负责、谁验收。例如把同一项配置指南修订分派给智能体，再由同事审查变更。', '创建工单，写明预期结果并分派给智能体。智能体在已连接的机器上接单执行，再交回结果供审查。', '在同一工单查看进度、阻塞、执行日志和交付结果。团队成员可审查变更并决定是否发布。']],
  ['tool:aionui', aionGuide,
    ['Several roles need to coordinate on one shared deliverable. For example, one agent drafts a release brief while another checks its facts.', 'A lead agent starts with one request, assigns subtasks to teammates, and gathers results. They share a working folder.', 'See assignments on the shared board. Teammates can hand off updates through the mailbox.'],
    ['同一个交付物需要多个角色配合。例如一个智能体写发布简报，另一个核事实。', '主智能体接收一个目标，再向队友分工并汇总。队友共享工作文件夹。', '在共享看板上查分工，队友可通过邮箱交接进展。']],
  ['tool:codeg', codegGuide,
    ['A conversation is already underway and the lead needs an independent check or a clearly separable task. For example, ask a second agent to find missing test cases.', 'With delegation enabled, the lead gives a worker a self-contained brief. The worker starts a separate session.', 'Open the worker’s session to see its work. The lead collects the result in the original conversation.'],
    ['主会话正在推进，需要一次独立审阅或可单独完成的子任务。例如请另一个智能体找遗漏的测试用例。', '启用委派后，主智能体把目标和必要上下文交给工作者，工作者开启独立会话。', '可打开工作者会话查看过程，结果由主智能体收回原会话。']],
  ['tool:herdr', 'https://github.com/herdrdev/herdr/blob/master/distribution/agent-guide.md#what-herdr-is',
    ['You work in the terminal and need to keep several agent sessions running across projects or SSH reconnects.', 'Run agents in separate panes, organized into tabs and project workspaces.', 'Check the sidebar for agents waiting on you and jump straight to their panes.'],
    ['平时在终端开发，经常在几个项目的智能体会话间切换，或者断开 SSH 后还要回来接着看。', '把智能体放进独立终端窗格，按项目组织标签页和工作区。', '从侧栏找出正在等你输入的智能体，直接跳到对应窗格。']],
  ['tool:magpie', 'https://usemagpie.ai/docs/start#gateway',
    ['You want to keep your usual coding client while trying a different model through a provider API you can use.', 'Choose a provider and model for the client. The local gateway routes its requests.', 'View which provider and model handled the request in Magpie. Continue the coding task in the original client.'],
    ['想保留熟悉的编码客户端，但希望用已有授权的接口换一家提供商或试另一个模型。', '为客户端选提供商和模型，本地网关按配置转发请求。', '在 Magpie 查看请求实际走了哪家提供商、用了哪个模型，编码任务仍在原客户端跟进。']],
  ['tool:orca', 'https://github.com/stablyai/orca/blob/main/docs/site/content/docs/first-session.mdx',
    ['Several agents need to edit the same repository in parallel, or you want to compare two implementations of the same change.', 'Create a Git worktree for each task or attempt and start an agent there.', 'Open each worktree’s diff, inspect and annotate its changes, and choose what to keep.'],
    ['多个智能体要同时改同一仓库，或想对比同一需求的两种实现，分别审查各自的改动。', '为每项任务或每种尝试创建一个 Git 工作树，再在里面启动智能体。', '分别打开各工作树的改动，审查并标注，再决定保留哪份。']],
  ['tool:t3-code', t3Guide,
    ['You want to review delegated work beside the main implementation conversation.', 'A parent coding thread delegates work to subagents.', 'Open a child thread beside the parent. Requests for approval or input go to the parent.'],
    ['想在主编程会话旁边查看子任务，一边实现一边审阅。', '主编程会话将工作委派给子智能体。', '可在主会话旁打开子会话。批准和输入请求回到主会话。']],
  ['tool:antigravity-swarm', 'https://antigravity.google/docs/swarm',
    ['A larger task can be split into parallel work and a separate verification step.', 'A coordinator assigns work to parallel workers and a verifier.', 'Follow assignments, messages, and test results on the shared live board.'],
    ['一个较大的任务可以并行拆分，并安排独立验证。', '协调者把任务分给并行工作的智能体，并安排验证者。', '在共享看板上查看分工、消息和测试结果。']],
];

// Original diagrams. Only fixed, localized labels enter the SVG markup.
function reviewFlow(orca, t, notices = false) {
  const title = orca ? 'Orca' : 'n8n';
  const subtitle = orca ? t('Task dependencies', '任务依赖') : t('Data flow · v1', '数据流 · v1');
  const desc = notices
    ? t('Each worker checks one notice. The editor’s decision cannot replace a missing report.', '每人核查一份公告。编辑的决定不能替代缺失的核查报告。')
    : orca
    ? t('Two independent assignments. Review needs both reports and a recorded decision.', '两项任务可独立开始。两份报告齐备且决策已记录后才能送审。')
    : t('Run the upper branch first, then the lower one. Check the merged findings before review.', '先执行上方分支，再执行下方分支。汇合后还要判断报告内容才能送审。');
  const text = (x,y,s) => `<text x="${x}" y="${y}" text-anchor="middle">${s}</text>`;
  const box = (x,y,w,s) => `<rect x="${x-w/2}" y="${y-18}" width="${w}" height="36" rx="7" stroke="currentColor" fill="var(--bg)"/>${text(x,y+5,s)}`;
  const path = d => `<path d="${d}" stroke="currentColor" stroke-width="1.7" fill="none" stroke-linejoin="round"/>`;
  const arrow = (x,y) => path(`M${x-4} ${y-5}l4 5 4-5`);
  const tasks = orca
    ? path('M160 80V95H84V109 M160 95H236V109 M84 148V164H236V148 M160 164V179')
      + arrow(84,109) + arrow(236,109)
      + box(84,130,134,notices ? t('Check notice A','核查公告 A') : t('A · Fact check','执行者 A 核事实'))
      + box(236,130,134,notices ? t('Check notice B','核查公告 B') : t('B · Link check','执行者 B 查链接'))
    : path('M160 80V88H32V159H76 M32 111H76 M71 106L76 111L71 116 M71 154L76 159L71 164 M243 111H288V159H243 M288 159V181H160V187')
      + box(160,111,166,t('1 · Fact service','1 · 事实核查服务'))
      + box(160,159,166,t('2 · Link service','2 · 链接检查服务'));
  const mid = orca ? 200 : 208;
  return `<div class="bench-panel ${orca ? 'bench-orca' : 'bench-n8n'}"><svg viewBox="0 0 320 354" role="img" aria-label="${title} · ${desc}">
    <text x="18" y="29" class="bench-name">${title}</text><text x="302" y="28" text-anchor="end">${subtitle}</text>
    <rect x="63" y="44" width="194" height="36" rx="18" fill="currentColor"/>
    <g class="bench-inverse">${text(160,67,orca ? t('Coordinator','协调者分派任务') : t('Trigger · Draft','触发器收到草稿'))}</g>
    ${tasks}${arrow(160,mid-21)}
    ${box(160,mid,190,orca ? t('Both reports ready','两份报告齐备') : 'Merge → Aggregate')}
    ${path(`M160 ${mid+18}V242`)}${arrow(160,242)}
    ${box(160,263,206,orca ? t('Decision gate','决策关卡') : t('IF · Both checks pass?','IF · 两项都通过？'))}
    ${path('M160 281V295H84V307 M160 295H236V307')}${arrow(84,307)}${arrow(236,307)}
    ${box(84,328,134,orca ? t('Open · Hold','待决定 · 暂停') : t('No · Revise','否 · 退回修改'))}
    ${box(236,328,134,notices ? t('Update draft','更正草稿') : orca ? t('Allow · Review','已放行 · 送审') : t('Yes · Review','是 · 送审'))}
  </svg><p>${desc}</p></div>`;
}

function decisionFlow(agent, t) {
  const name = agent ? 'AutoLoop' : 'n8n';
  const title = agent ? t('Rule → agent', '规则分派') : t('Node → node', '节点传递');
  const desc = agent
    ? t('A compatible agent resumes the conversation with the editor’s answer.', '支持续接的智能体拿到编辑的答复，回到原会话。')
    : t('The workflow reloads saved data and tests the submitted choice.', '工作流载入已保存的数据，按表单答复选择分支。');
  const steps = agent ? [
    t('Rule assigns a researcher', '规则分派核查智能体'),
    t('Compare both notices', '比对两份公告'),
    t('Ask the editor', '询问编辑，等待答复'),
    t('Resume and check source', '续接会话，复核来源'),
  ] : [
    t('Receive both notices', '接收两份公告'),
    t('Pass dates and sources', '传入日期与来源编号'),
    t('Wait for the form', 'Wait 等待表单提交'),
    t('IF · Valid selection?', 'IF 是否选定有效来源？'),
  ];
  const state = agent ? t('Pending question', '保存待答问题') : t('Execution data', '保存执行数据');
  const line = d => `<path d="${d}" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/>`;
  const down = (x,y) => line(`M${x} ${y}v15m-4-4 4 4 4-4`);
  const label = (x,y,s) => `<text text-anchor="middle" x="${x}" y="${y}">${s}</text>`;
  const rows = steps.map((s,i) => {
    const y = [48,104,160,244][i];
    const waiting = i === 2;
    return `<g transform="translate(0 ${y})">
      <rect x="32" width="256" height="${waiting ? 64 : 36}" rx="${waiting ? 12 : 7}" stroke="currentColor" fill="${waiting ? 'currentColor' : 'var(--bg)'}"/>
      <g class="${waiting ? 'bench-inverse' : ''}">
        ${waiting ? line('M55 21V43M61 21V43') : label(58,23,'0' + (i+1))}
        ${label(175,23,s)}${waiting ? label(175,46,state) : ''}
      </g>${i === 3 ? '' : down(160,waiting ? 65 : 37)}
    </g>`;
  }).join('');
  return `<div class="bench-panel ${agent ? 'bench-autoloop' : 'bench-n8n'}"><svg viewBox="0 0 320 350" role="img" aria-label="${name} · ${desc}">
    <text x="18" y="29" class="bench-name">${name}</text><text x="302" y="28" text-anchor="end">${title}</text>
    ${rows}${line('M160 280V292H84 M160 292H236')}${down(84,292)}${down(236,292)}
    <rect x="17" y="311" width="134" height="33" rx="16" fill="var(--bg)" stroke="currentColor"/>
    <rect x="169" y="311" width="134" height="33" rx="16" fill="var(--bg)" stroke="currentColor"/>
    ${label(84,332,t('Update draft','更正草稿'))}${label(236,332,t('Check again','退回核查'))}
  </svg><p>${desc}</p></div>`;
}

function delegationFlow(t) {
  const desc = t('Send one question to a reviewer and get the evidence back in the original chat.', '把一个具体问题交给复核者，证据回到原会话。');
  const label = (x,y,s) => `<text x="${x}" y="${y}" text-anchor="middle">${s}</text>`;
  return `<div class="bench-panel bench-antumi"><svg viewBox="0 0 320 350" role="img" aria-label="Antumi · ${desc}">
    <text x="18" y="29" class="bench-name">Antumi</text>
    <text x="302" y="28" text-anchor="end">${t('Delegation','会话委派')}</text>
    <rect x="40" y="47" width="240" height="43" rx="9" fill="currentColor"/>
    <g class="bench-inverse">${label(160,73,t('Editor’s chat · Draft','编辑的主会话 · 草稿'))}</g>
    <g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round">
      <path d="M82 90V172m-5-5 5 5 5-5 M238 177V94m-5 5 5-5 5 5"/>
      <rect x="40" y="177" width="240" height="54" rx="9"/>
      <path d="M280 68H307V259H160V278m-5-5 5 5 5-5" stroke-dasharray="5 3"/>
    </g>
    <rect x="12" y="113" width="140" height="37" rx="7" fill="var(--bg)" stroke="currentColor"/>
    <rect x="173" y="113" width="130" height="37" rx="7" fill="var(--bg)" stroke="currentColor"/>
    ${label(82,136,t('@ Ask reviewer','@ 委派核查'))}${label(238,136,t('Return source','回传出处'))}
    ${label(160,198,t('Reviewer checks dates','复核者比对两份公告'))}
    ${label(160,218,t('Preview or public opening?','预展还是正式开放？'))}
    <rect x="40" y="282" width="240" height="53" rx="9" fill="var(--bg)" stroke="currentColor"/>
    ${label(160,303,t('Editor decides','编辑根据回传依据决定'))}
    ${label(160,323,t('Revise or ask for more','修改草稿或继续追问'))}
  </svg><p>${desc}</p></div>`;
}

export function workbenchFigure(claim, locale, cite) {
  const t = (en, zh) => locale === 'zh' ? zh : en;
  if (claim === 'claim:three-flow') {
    const headers = t(['Tool', 'What starts the work?', 'What is pending?', 'What happens next?'],
      ['工具', '怎样启动', '等待什么', '如何继续']);
    const rows = t([
      ['AutoLoop', 'Rule matches event', 'Answer to a question', 'Agent checks evidence'],
      ['Orca', 'Coordinator assigns work', 'Both reports and a decision', 'Dependent task becomes ready'],
      ['n8n', 'Trigger supplies data', 'Form submission', 'IF routes the answer'],
      ['Antumi', 'Delegate in chat', 'Reviewer’s findings', 'Editor decides in the original chat'],
    ], [
      ['AutoLoop', '事件匹配规则', '编辑答复', '智能体复核证据'],
      ['Orca', '协调者分派任务', '两份报告和决策结果', '依赖满足，任务就绪'],
      ['n8n', '触发器传入数据', '表单提交', 'IF 按条件分流'],
      ['Antumi', '主会话中委派复核', '复核者回传依据', '编辑在原会话决定是否改稿'],
    ]);
    const heading = t('One example · Two conflicting museum notices', '同一案例 · 两份博物馆公告的日期冲突');
    return `<figure class="article-figure workbench-figure flow-four">
      <div class="tool-comparison-scroll" role="region" tabindex="0" aria-label="${heading}">
        <table class="tool-comparison"><thead><tr>${headers.map(h => `<th scope="col">${h}</th>`).join('')}</tr></thead>
        <tbody>${rows.map(([tool,...cells]) => `<tr><th scope="row">${tool}</th>${cells.map(cell => `<td>${cell}</td>`).join('')}</tr>`).join('')}</tbody></table>
      </div>
      <div class="bench-grid">${decisionFlow(true,t)}${reviewFlow(true,t,true)}${decisionFlow(false,t)}${delegationFlow(t)}</div>
      <figcaption>${heading}${cite(claim)}</figcaption></figure>`;
  }
  const flows = {
    'claim:orchestration-choice': [true, false],
    'claim:orca-dag': [true],
    'claim:n8n-branches': [false],
  }[claim];
  if (flows) {
    return `<figure class="article-figure workbench-figure"><div class="bench-grid">${flows.map(orca => reviewFlow(orca, t)).join('')}</div>
      <figcaption>${t('Example · Reviewing a draft', '示例 · 草稿送审流程')}${cite(claim)}</figcaption></figure>`;
  }
  const panels = {
    'claim:antumi-delegation': ['antumi'],
    'claim:orca-worktree-review': ['orca'],
    'claim:workbench-modes': ['antumi', 'orca'],
    'claim:workbench-quota': ['quota'],
  }[claim];
  if (!panels) return '';
  const icons = {
    chat: 'M-11-8H11V6H-3L-9 11V6H-11Z M-6-3H6 M-6 1H2',
    file: 'M-8-11H3L8-6V11H-8Z M3-11V-6H8 M-4-1H4 M-4 4H2',
    branch: 'M-6-5V6 M-6 3Q6 3 6-5 M-6-5a3 3 0 1 0 0-6a3 3 0 1 0 0 6 M6-5a3 3 0 1 0 0-6a3 3 0 1 0 0 6 M-6 6a3 3 0 1 0 0 6a3 3 0 1 0 0-6',
    review: 'M5 5L11 11 M8-2a10 10 0 1 0-20 0a10 10 0 1 0 20 0 M-7-2L-3 2L3-5',
    clock: 'M10 0a10 10 0 1 0-20 0a10 10 0 1 0 20 0 M0-6V0L5 3',
    swap: 'M-10-4H10L5-9 M10 4H-10L-5 9',
    pause: 'M-5-8V8 M5-8V8',
  };
  const draw = kind => {
    const quota = kind === 'quota';
    const orca = kind === 'orca';
    const title = quota ? t('At the usage limit', '额度用尽时') : orca ? 'Orca' : 'Antumi';
    const sub = quota ? t('Two options', '两种选择') : orca ? t('Parallel fixes', '并行修复') : t('Delegated review', '委派审查');
    const desc = quota ? t('Switch to an eligible account or wait for a reset. Check the last completed step before continuing.', '换用可用账号或等待额度恢复，继续前核对上一步。')
      : orca ? t('Give two worktrees the same bug. Compare the diffs and tests before choosing a fix.', '在两个工作树中修复同一个问题，比较改动和测试结果后再选方案。')
      : t('The main chat sends a patch to a reviewer and receives the findings in the same thread.', '主会话把补丁交给审查者，审查意见回到同一个会话。');
    const icon = (x, y, name) => `<path transform="translate(${x} ${y})" d="${icons[name]}" stroke="currentColor" stroke-width="1.9" fill="none" stroke-linejoin="round" stroke-linecap="round"/>`;
    const label = (x, y, s) => `<text x="${x}" y="${y}" text-anchor="middle">${s}</text>`;
    const card = (x, glyph, name) => `<rect x="${x - 67}" y="116" width="134" height="62" rx="9" fill="var(--bg)" stroke="currentColor" stroke-opacity=".45"/>${icon(x,137,glyph)}${label(x,166,name)}`;
    const fork = `<path d="M160 92V103H84V112 M160 103H236V112 M84 178V193H236V178 M160 193V204" />
      <path d="M80 108L84 112L88 108 M232 108L236 112L240 108 M156 200L160 204L164 200"/>`;
    const loop = `<path d="M84 92V112 M80 108L84 112L88 108 M84 178V193H236V178 M232 182L236 178L240 182 M236 116V96 M232 100L236 96L240 100"/>`;
    const cards = quota ? card(84, 'swap', t('Switch account','切换账号')) + card(236, 'clock', t('Wait for reset','等待恢复'))
      : orca ? card(84,'branch',t('Worktree A','工作树 A')) + card(236,'branch',t('Worktree B','工作树 B'))
      : card(84,'file',t('Send patch','提交补丁')) + card(236,'review',t('Return notes','回传意见'));
    const start = quota ? t('Chat paused','会话暂停') : orca ? t('Same bug','同一个缺陷') : t('Main chat','主会话');
    const end = quota ? t('Check progress','核对进度') : orca ? t('Compare diffs','对比改动') : t('Reviewer','审查者');
    return `<div class="bench-panel bench-${kind}"><svg viewBox="0 0 320 266" role="img" aria-label="${title} · ${desc}">
      <text x="17" y="30" class="bench-name">${title}</text><text x="303" y="29" text-anchor="end">${sub}</text>
      <rect x="47" y="48" width="226" height="44" rx="22" fill="currentColor"/>
      <g class="bench-inverse">${icon(76,70,quota ? 'pause' : orca ? 'file' : 'chat')}${label(171,75,start)}</g>
      <g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round">${quota || orca ? fork : loop}</g>
      ${cards}
      <rect x="66" y="${orca || quota ? 208 : 193}" width="188" height="40" rx="20" stroke="currentColor" fill="var(--bg)"/>
      ${icon(91,orca || quota ? 228 : 213,quota || orca ? 'review' : 'chat')}${label(172,orca || quota ? 233 : 218,end)}
    </svg><p>${desc}</p></div>`;
  };
  const caption = panels[0] === 'quota'
    ? t('Antumi v0.23.0 and Orca v1.4.297 · Orca requires automatic switching to be enabled for automatic resumption.', 'Antumi v0.23.0 与 Orca v1.4.297 · Orca 自动续聊需先开启自动切号。')
    : t('Illustrative workflow · AIwiki', '工作流程示意图 · AIwiki');
  return `<figure class="article-figure workbench-figure"><div class="bench-grid">${panels.map(draw).join('')}</div><figcaption>${caption}${cite(claim)}</figcaption></figure>`;
}
