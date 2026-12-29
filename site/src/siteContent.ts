export type Skill = {
  name: string;
  displayName: string;
  summary: string;
  emphasis: string;
};

export type RuntimeInstall = {
  name: string;
  code: string;
};

export type Runtime = {
  name: string;
  summary: string;
  notes: string;
  href: string;
};

export type PrepSignal = {
  label: string;
  value: string;
};

export type EvidenceStep = {
  label: string;
  detail: string;
};

export type CoachingExample = {
  id: "team" | "lead" | "replay";
  tabLabel: string;
  displayName: string;
  skill: string;
  situation: string;
  prompt: string;
  output: readonly {
    label: string;
    detail: string;
  }[];
};

const repoUrl = "https://github.com/NoahJenkins/vgc-coach";
const blobUrl = `${repoUrl}/blob/main`;

export const navLinks = [
  { label: "What It Does", href: "#what-it-does" },
  { label: "Coaching Tools", href: "#skills" },
  { label: "Try It", href: "#examples" },
  { label: "Trust", href: "#trust" },
  { label: "AI Tools", href: "#runtimes" },
  { label: "Getting Started", href: "#getting-started" },
];

export const quickFacts = [
  "Core tools cover meta research, team-building, audits, lead planning, and replay review.",
  "Codex, Claude Code, and OpenCode run the same shared coaching logic.",
  "Source-aware skills separate verified facts from inference.",
];

export const heroBullets = [
  "Current-format sources checked before advice",
  "Team, lead, and replay prep in one workspace",
  "Fixed evals and rubrics for coaching quality",
];

export const prepSignals: PrepSignal[] = [
  { label: "Rules", value: "Verified first" },
  { label: "Meta", value: "Live-source framed" },
  { label: "Leads", value: "Branch by matchup" },
  { label: "Review", value: "Decision-focused" },
];

export const evidenceSteps: EvidenceStep[] = [
  {
    label: "Format truth",
    detail: "Rules and legality are checked before a recommendation is treated as current.",
  },
  {
    label: "Coaching line",
    detail: "The answer narrows to a practical team, lead plan, matchup read, or replay lesson.",
  },
  {
    label: "Quality check",
    detail: "Fixed cases and rubrics judge whether the coaching behavior actually improved.",
  },
];

export const coreSkills: Skill[] = [
  {
    name: "vgc-meta-research",
    displayName: "Meta Research",
    summary:
      "Current Pokemon Champions meta snapshots, trend reads, and anti-meta openings grounded in live sources, not month-old guesses.",
    emphasis: "Current-format accuracy before advice.",
  },
  {
    name: "vgc-team-builder",
    displayName: "Team Builder",
    summary:
      "One practical, coherent team built around a target Pokemon, strategy, or anti-meta goal, not a pile of weak alternatives.",
    emphasis: "One real draft, not five halfhearted ones.",
  },
  {
    name: "vgc-team-audit",
    displayName: "Team Audit",
    summary:
      "Findings-first team reviews that fix real problems without stripping a team of its identity unless the identity itself is the problem.",
    emphasis: "Clear problems, direct fixes, honest tradeoffs.",
  },
  {
    name: "vgc-lead-planner",
    displayName: "Lead Planner",
    summary:
      "Default leads, preserve targets, matchup branches, and turn-one priorities for the shells you actually run into.",
    emphasis: "Turn planning that holds up in a real set.",
  },
  {
    name: "vgc-battle-review",
    displayName: "Battle Review",
    summary:
      "Replay and turn-log review that separates the decisions that actually changed the game from variance and hindsight bias.",
    emphasis: "Focus on the moves that mattered.",
  },
];

export const coachingExamples: CoachingExample[] = [
  {
    id: "team",
    tabLabel: "Build a team",
    displayName: "Turn one idea into one coherent six",
    skill: "vgc-team-builder",
    situation: "You want to build around a favorite without losing sight of the field.",
    prompt:
      "Build me one practical current-format team around Mega Blastoise. Explain each slot, the default game plan, and the two matchups I should test first.",
    output: [
      {
        label: "Format lock",
        detail: "Verify the active regulation and Mega Blastoise legality before selecting partners.",
      },
      {
        label: "Six-slot plan",
        detail: "Present one finished draft with clear roles, speed assumptions, and a default mode.",
      },
      {
        label: "Test queue",
        detail: "Name the matchup pressures that could force the first revision.",
      },
    ],
  },
  {
    id: "lead",
    tabLabel: "Plan leads",
    displayName: "Write the first turns before the set",
    skill: "vgc-lead-planner",
    situation: "Your six are set; you need branches you can recall under the round clock.",
    prompt:
      "Plan leads for this team into rain, hard Trick Room, and fast balance. Give me a default four, preserve targets, turn-one priorities, and the clue that makes me switch plans.",
    output: [
      {
        label: "Default four",
        detail: "Choose a lead pair and back two with an explicit matchup job for each slot.",
      },
      {
        label: "Branch cue",
        detail: "Tie each alternate line to something visible at team preview.",
      },
      {
        label: "Turn one",
        detail: "State the priority and the risk to avoid instead of scripting an imaginary game.",
      },
    ],
  },
  {
    id: "replay",
    tabLabel: "Review a replay",
    displayName: "Find the decision that changed the game",
    skill: "vgc-battle-review",
    situation: "A close loss feels noisy; you want a useful practice adjustment, not hindsight.",
    prompt:
      "Review this battle log. Separate controllable decisions from variance, identify the earliest high-impact mistake, and give me one rule to practice in the next session.",
    output: [
      {
        label: "Decision point",
        detail: "Locate the earliest choice that materially narrowed the winning line.",
      },
      {
        label: "Alternatives",
        detail: "Compare realistic options using only information revealed at that turn.",
      },
      {
        label: "Practice rule",
        detail: "Convert the lesson into one repeatable cue for the next set.",
      },
    ],
  },
];

export const supportSkills: Skill[] = [
  {
    name: "vgc-format-verifier",
    displayName: "Format Verifier",
    summary: "Checks legality, regulation, and current-format rules before any coaching advice is given.",
    emphasis: "Official rules before community interpretation.",
  },
  {
    name: "vgc-source-verifier",
    displayName: "Source Verifier",
    summary: "Audits whether a rules, usage, or matchup claim is actually sourced, and flags clearly when it is not.",
    emphasis: "Source and inference are never mixed without a label.",
  },
  {
    name: "vgc-calcs-assistant",
    displayName: "Calcs Assistant",
    summary:
      "Damage, survival, speed, and benchmark checks. With complete inputs and the local browser helper available, damage, KO, and survival can be verified exactly. Speed remains assumption-framed unless a verified exact source confirms it.",
    emphasis: "Honest about what is exact and what is estimated.",
  },
  {
    name: "vgc-opponent-scout",
    displayName: "Opponent Scout",
    summary: "Turns public information about an opponent into likely team shells, possible techs, and practical prep notes.",
    emphasis: "Useful scouting without pretending to know the unknowable.",
  },
  {
    name: "vgc-practice-journal",
    displayName: "Practice Journal",
    summary:
      "Compresses testing session notes into actionable changes, patterns worth repeating, and follow-up questions for next session.",
    emphasis: "Actionable practice loops, not emotional recaps.",
  },
];

export const runtimes: Runtime[] = [
  {
    name: "Codex",
    summary: "Primary AI tool for this repo.",
    notes:
      "Build and install the generated Codex plugin package with three commands, then restart Codex. If you already have a personal Codex marketplace, use the codex plugin add command that the installer prints.",
    href: `${blobUrl}/docs/runtime/codex.md`,
  },
  {
    name: "Claude Code",
    summary: "Full support via the same shared coaching logic.",
    notes:
      "Add the repo marketplace and install the packaged plugin with two commands. Restart Claude Code and the skills are ready, no repo clone needed.",
    href: `${blobUrl}/docs/runtime/claude-code.md`,
  },
  {
    name: "OpenCode",
    summary: "Secondary support with its own setup notes.",
    notes:
      "Add the git-install plugin to opencode.json. OpenCode handles the download and wiring automatically on next restart.",
    href: `${blobUrl}/docs/runtime/opencode.md`,
  },
];

export const principles = [
  "Verify current meta, rules, and legality before presenting them as fact.",
  "Prefer official rules sources over community interpretation.",
  "Keep the coaching logic consistent across every AI tool you use.",
  "Judge coaching changes against test cases and scoring rubrics, not just whether the wording improved.",
];

export const runtimeInstalls: RuntimeInstall[] = [
  {
    name: "Codex",
    code: "git clone https://github.com/NoahJenkins/vgc-coach.git\ncd vgc-coach\npython3 tools/build_plugins.py build\npython3 tools/install_codex_plugin.py\ncodex plugin add vgc-coach-codex@vgc-coach",
  },
  {
    name: "Claude Code",
    code: "claude plugin marketplace add NoahJenkins/vgc-coach \\\n  --sparse .claude-plugin plugins\nclaude plugin install vgc-coach-claude@vgc-coach",
  },
  {
    name: "OpenCode",
    code: '// opencode.json\n{\n  "plugin": [\n    "vgc-coach-opencode@git+https://github.com/NoahJenkins/vgc-coach.git"\n  ]\n}',
  },
];

export const gettingStartedSteps = [
  {
    title: "Ask a real coaching question",
    body: "The fastest way to understand what it can do is to ask a real question.",
    code: "\"Build me a Pokemon Champions team around Mega Blastoise.\"\n\"Plan my leads into common rain teams.\"",
  },
];

export const repoLayers = [
  {
    title: "One shared coaching engine",
    body: "The coaching logic lives in one place. Every AI tool you use gets the same instructions, so the quality is consistent regardless of which tool you prefer.",
  },
  {
    title: "Thin connectors per AI tool",
    body: "Codex, Claude Code, and OpenCode each have a small connector that plugs into the shared coaching logic. Nothing gets duplicated or diverges.",
  },
  {
    title: "Test cases and scoring rubrics",
    body: "Fixed test cases and scoring criteria mean you can tell if a coaching change actually improved the output, not just the wording.",
  },
  {
    title: "Per-tool setup notes",
    body: "Each AI tool has its own documentation covering setup quirks and known limitations, without forking the actual coaching behavior.",
  },
];

export const footerLinks = [
  { label: "GitHub Repo", href: repoUrl },
  { label: "README", href: `${blobUrl}/README.md` },
  { label: "Contributing", href: `${blobUrl}/CONTRIBUTING.md` },
  { label: "Security", href: `${blobUrl}/SECURITY.md` },
  { label: "License", href: `${blobUrl}/LICENSE` },
];
