import { trustData } from "./generated/trustData.ts";
import { html } from "./html.ts";
import {
  coachingExamples,
  coreSkills,
  evidenceSteps,
  footerLinks,
  gettingStartedSteps,
  heroBullets,
  navLinks,
  prepSignals,
  principles,
  quickFacts,
  repoLayers,
  runtimeInstalls,
  runtimes,
  supportSkills,
} from "./siteContent.ts";

/** Renders the page body in its initial state; site.js adds the behavior. */
export function renderPage(now = Date.now()): string {
  const isFresh = now <= Date.parse(trustData.regulation.fresh_until);
  const page = html`
  <a class="skip-link" href="#main-content">
    Skip to content
  </a>
  <div class="page-shell" id="top">
    <div class="background-texture" aria-hidden="true"></div>
    <header class="site-header">
      <a class="brand" href="#top">
        <span class="brand-mark" aria-hidden="true">
          VGC
        </span>
        <span class="brand-copy">
          <strong>Coach</strong>
          <span>Open-source skill workspace</span>
        </span>
      </a>
      <div
        class="site-nav-shell"
        data-open="false"
      >
        <nav class="site-nav" aria-label="Primary" id="primary-navigation">
          ${navLinks.map((link) => html`
            <a href="${link.href}">
              ${link.label}
            </a>
          `)}
          <a
            class="site-nav-link-external"
            href="https://github.com/NoahJenkins/vgc-coach"
            aria-label="View the VGC Coach repository on GitHub"
            target="_blank" rel="noreferrer"
          >
            View Repo
          </a>
        </nav>
      </div>
      <div class="header-actions">
        <button
          class="theme-toggle"
          type="button"
          aria-label="Switch to dark mode"
          aria-pressed="false"
        >
          <span class="theme-toggle-track" aria-hidden="true">
            <span class="theme-toggle-icon"></span>
          </span>
          <span class="theme-toggle-label"></span>
        </button>
        <a
          class="button button-ghost header-repo-link"
          href="https://github.com/NoahJenkins/vgc-coach"
          aria-label="View the VGC Coach repository on GitHub"
          target="_blank" rel="noreferrer"
        >
          View Repo
        </a>
        <button
          class="button button-ghost header-menu-toggle"
          type="button"
          aria-controls="primary-navigation"
          aria-expanded="false"
        >
          <span class="header-menu-toggle-icon" aria-hidden="true">
            <span></span>
            <span></span>
            <span></span>
          </span>
          <span data-menu-label>Menu</span>
        </button>
      </div>
    </header>

    <main id="main-content">
      <section class="hero section">
        <div class="hero-copy">
          <div class="eyebrow">Pokemon Champions prep room</div>
          <h1>
            A sharper coaching layer for current-format VGC prep.
          </h1>
          <p class="hero-intro">
            VGC Coach is an open-source coaching workspace that gives
            Codex, Claude Code, and OpenCode structured tools for
            team-building, meta research, lead planning, replay review, and
            consistent prep work, grounded in current format rules instead
            of guesses.
          </p>
          <div class="hero-actions">
            <a class="button button-primary" href="#getting-started">
              Start Using It
            </a>
            <a class="button button-secondary" href="#skills">
              Explore Skills
            </a>
          </div>
          <ul class="hero-bullets">
            ${heroBullets.map((bullet) => html`
              <li>${bullet}</li>
            `)}
          </ul>
        </div>

        <aside class="hero-console" aria-label="VGC Coach prep console">
          <div class="console-topline">
            <span>Prep console</span>
            <strong>Source-aware</strong>
          </div>
          <div class="bracket-map">
            <div class="bracket-board-top">
              <span>Top cut</span>
              <strong>Matchup route</strong>
            </div>
            <svg
              class="tournament-bracket"
              viewBox="0 0 620 260"
              role="img"
              aria-label="Tournament bracket route from verified sources to team plan"
            >
              <title>Top-cut matchup bracket showing rules, meta, leads, and review paths into one team plan</title>
              <g class="bracket-entries">
                ${[
                  { y: 24, seed: "01", label: "Rules" },
                  { y: 54, seed: "02", label: "Meta" },
                  { y: 84, seed: "03", label: "Team" },
                  { y: 114, seed: "04", label: "Calcs" },
                  { y: 154, seed: "05", label: "Scout" },
                  { y: 184, seed: "06", label: "Leads" },
                  { y: 214, seed: "07", label: "Replay" },
                  { y: 244, seed: "08", label: "Journal" },
                ].map((entry) => html`
                  <g>
                    <circle cx="22" cy="${entry.y}" r="10" />
                    <text class="bracket-seed" x="22" y="${entry.y + 4}">
                      ${entry.seed}
                    </text>
                    <text class="bracket-entry-label" x="40" y="${entry.y + 4}">
                      ${entry.label}
                    </text>
                  </g>
                `)}
              </g>

              <g class="bracket-line">
                <path d="M106 24 H142 V54 H106" />
                <path d="M106 84 H142 V114 H106" />
                <path d="M142 39 H178 V99 H142" />
                <path d="M106 154 H142 V184 H106" />
                <path d="M106 214 H142 V244 H106" />
                <path d="M142 169 H178 V229 H142" />
                <path d="M178 69 H222 V199 H178" />
                <path d="M222 134 H286" />
              </g>

              <path class="route-line route-primary" d="M178 69 H222 V92 H250 V116 H292 V134 H340" />
              <path class="route-line route-alt" d="M178 229 H214 V202 H250 V178 H292 V154 H340" />
              <path class="route-line route-risk" d="M142 99 H198 V134 H252 V154 H292" />
              <path class="route-line route-risk" d="M142 169 H198 V154 H252 V134 H292" />

              <g class="bracket-finish">
                <circle cx="364" cy="134" r="17" />
                <path d="M352 134 H376" />
                <path d="M364 122 V146" />
              </g>

              <g class="bracket-labels">
                <text x="424" y="54">Safe lead</text>
                <text x="424" y="91">Pivot line</text>
                <text x="424" y="128">Risk to verify</text>
                <text x="424" y="200">Team plan</text>
              </g>
              <g class="bracket-key-lines">
                <path class="route-primary" d="M384 48 H414" />
                <path class="route-alt" d="M384 85 H414" />
                <path class="route-risk" d="M384 122 H414" />
                <path class="bracket-line-sample" d="M384 194 H414" />
              </g>
            </svg>
          </div>
          <div class="console-grid">
            ${prepSignals.map((signal) => html`
              <div class="signal-tile">
                <span>${signal.label}</span>
                <strong>${signal.value}</strong>
              </div>
            `)}
          </div>
          <div class="evidence-panel">
            <div class="panel-label">Evidence queue</div>
            ${evidenceSteps.map((step, index) => html`
              <div class="evidence-row">
                <span>${String(index + 1).padStart(2, "0")}</span>
                <div>
                  <strong>${step.label}</strong>
                  <p>${step.detail}</p>
                </div>
              </div>
            `)}
          </div>
        </aside>
      </section>

    <section class="section split-section" id="what-it-does">
      <div class="section-heading">
        <div class="eyebrow">What it does</div>
        <h2>A control room for the coaching questions that decide sets.</h2>
      </div>
      <div class="split-copy">
        <p>
          VGC Coach gives your AI assistant structured, quality-controlled
          coaching tools for real Pokemon Champions prep: current meta
          research, team-building, matchup planning, replay feedback, and
          practice tracking.
        </p>
        <p>
          The coaching logic is shared across every supported AI tool, so
          it stays consistent. Fixed test cases and scoring rubrics exist so
          you can tell when a change actually made the coaching better, not
          just whether it sounds better.
        </p>
        <ul class="trust-list" aria-label="VGC Coach quality checks">
          ${quickFacts.map((fact) => html`
            <li>${fact}</li>
          `)}
        </ul>
      </div>
    </section>

    <section class="section" id="skills">
      <div class="section-heading compact">
        <div class="eyebrow">Core coaching tools</div>
        <h2>Five lanes through the same prep wall.</h2>
      </div>
      <div class="skill-grid">
        ${coreSkills.map((skill) => html`
          <article class="skill-card skill-card-core">
            <p class="card-kicker">Core tool</p>
            <h3>${skill.displayName}</h3>
            <p class="skill-slug">${skill.name}</p>
            <p>${skill.summary}</p>
            <span>${skill.emphasis}</span>
          </article>
        `)}
      </div>
    </section>

    <section class="section examples-layout" id="examples">
      <div class="section-heading compact">
        <div class="eyebrow">Try a coaching tool</div>
        <h2>Bring a real prep question. Get a usable next move.</h2>
        <p class="section-intro">
          These abbreviated examples show the shape of the coaching, not a
          frozen meta answer. Current-format claims are verified live when
          you use the tool.
        </p>
      </div>
      <div class="example-desk">
        <div
          class="example-tabs"
          role="tablist"
          aria-label="Coaching example"
        >
          ${coachingExamples.map((example, index) => html`
            <button
              class="example-tab"
              id="example-tab-${example.id}"
              type="button"
              role="tab"
              aria-selected="${index === 0 ? "true" : "false"}"
              aria-controls="example-panel-${example.id}"
              tabindex="${index === 0 ? 0 : -1}"
            >
              <span>${String(index + 1).padStart(2, "0")}</span>
              <strong>${example.tabLabel}</strong>
              <small>${example.skill}</small>
            </button>
          `)}
        </div>
        <div class="example-panels">
          ${coachingExamples.map((example, index) => html`
            <article
              class="example-panel"
              id="example-panel-${example.id}"
              role="tabpanel"
              aria-labelledby="example-tab-${example.id}"
              tabindex="0"
              ${index === 0 ? "" : "hidden"}
            >
              <div class="example-brief">
                <p class="card-kicker">Prep brief</p>
                <h3>${example.displayName}</h3>
                <p>${example.situation}</p>
              </div>
              <div class="prompt-block">
                <div class="prompt-topline">
                  <span>Copyable prompt</span>
                  <button
                    type="button"
                    class="copy-button"
                  >
                    Copy prompt
                  </button>
                </div>
                <p data-prompt>${example.prompt}</p>
                <p class="copy-status" aria-live="polite"></p>
              </div>
              <div class="output-sheet">
                <div class="output-heading">
                  <span>Representative output</span>
                  <small>Abbreviated</small>
                </div>
                <ol>
                  ${example.output.map((item) => html`
                    <li>
                      <strong>${item.label}</strong>
                      <span>${item.detail}</span>
                    </li>
                  `)}
                </ol>
              </div>
              <p class="example-caveat">
                Live use rechecks current regulation and source-sensitive
                claims. This sample demonstrates structure, not current
                field evidence.
              </p>
            </article>
          `)}
        </div>
      </div>
    </section>

    <section class="section trust-layout" id="trust">
      <div class="section-heading compact">
        <div class="eyebrow">Trust and freshness</div>
        <h2>See what is fixed in the repo, and what still needs a live check.</h2>
        <p class="section-intro">
          This board is generated from versioned snapshots, source roles,
          eval fixtures, and rubrics in the repository. It reports the
          validation structure without pretending a live model just ran.
        </p>
      </div>
      <div class="trust-board">
        <article
          class="regulation-ticket"
          data-fresh-until="${trustData.regulation.fresh_until}"
        >
          <div class="ticket-topline">
            <span>Current repository snapshot</span>
            <strong>v${trustData.version}</strong>
          </div>
          <div class="ticket-status ${isFresh ? "fresh" : "stale"}">
            <span class="status-dot" aria-hidden="true"></span>
            <span data-stale-text="${trustData.regulation.stale_label}">
              ${isFresh ? trustData.regulation.fresh_label : trustData.regulation.stale_label}
            </span>
          </div>
          <h3>${trustData.regulation.name}</h3>
          <dl>
            <div>
              <dt>Starts</dt>
              <dd>
                <time datetime="${trustData.regulation.starts_at}">
                  ${trustData.regulation.starts_label}
                </time>
              </dd>
            </div>
            <div>
              <dt>Ends</dt>
              <dd>
                <time datetime="${trustData.regulation.ends_at}">
                  ${trustData.regulation.ends_label}
                </time>
              </dd>
            </div>
            <div>
              <dt>Source fetched</dt>
              <dd>
                <time datetime="${trustData.regulation.verified_at}">
                  ${trustData.regulation.verified_label}
                </time>
              </dd>
            </div>
          </dl>
          <a
            class="source-link"
            href="${trustData.regulation.source_url}"
            target="_blank" rel="noreferrer"
          >
            Open official regulation source
          </a>
          <p data-stale-text="${trustData.regulation.stale_note}">
            ${isFresh ? trustData.regulation.freshness_note : trustData.regulation.stale_note}
          </p>
        </article>

        <div class="trust-ledger">
          <article class="ledger-row">
            <div>
              <p class="ledger-label">Evaluation assets</p>
              <h3>
                ${trustData.evaluation.fixture_count} fixed cases ·
                ${trustData.evaluation.rubric_count} scoring rubrics
              </h3>
            </div>
            <p>${trustData.evaluation.scope_note}</p>
          </article>
          <article class="ledger-row">
            <div>
              <p class="ledger-label">Minimum source stack</p>
              <h3>${trustData.source_stack.required_sources.length} required roles configured</h3>
            </div>
            <ul class="source-stack-list">
              ${trustData.source_stack.required_sources.map((source) => html`
                <li>
                  <span>${source.role.replaceAll("_", " ")}</span>
                  <a href="${source.url}" target="_blank" rel="noreferrer">
                    ${source.name}
                  </a>
                </li>
              `)}
            </ul>
            <p>${trustData.source_stack.scope_note}</p>
          </article>
          <article class="ledger-row ledger-calc-row">
            <div>
              <p class="ledger-label">Exact-calculation boundary</p>
              <h3>${trustData.calculation_boundary.exact.join(" · ")} exact</h3>
            </div>
            <p>
              Speed stays assumption-framed unless a verified exact source
              confirms it. ${trustData.calculation_boundary.scope_note}
            </p>
          </article>
        </div>
      </div>
    </section>

    <section class="section runtimes-layout" id="runtimes">
      <div class="section-heading">
        <div class="eyebrow">Supported AI tools</div>
        <h2>One coaching engine, three ways to bring it into your workflow.</h2>
      </div>
      <div class="runtime-grid">
        ${runtimes.map((runtime) => html`
          <article class="runtime-card">
            <div class="runtime-topline">
              <h3>${runtime.name}</h3>
              <a
                href="${runtime.href}"
                aria-label="Open ${runtime.name} setup notes on GitHub"
                target="_blank" rel="noreferrer"
              >
                Setup notes
              </a>
            </div>
            <p class="runtime-summary">${runtime.summary}</p>
            <p>${runtime.notes}</p>
          </article>
        `)}
      </div>
    </section>

    <section class="section getting-started-layout" id="getting-started">
      <div class="section-heading compact">
        <div class="eyebrow">Getting started</div>
        <h2>Use it directly in the AI tool you already prefer.</h2>
      </div>
      <div class="timeline">
        <article class="timeline-card">
          <div class="timeline-marker">01</div>
          <div class="timeline-copy">
            <h3>Install as a plugin</h3>
            <p>Pick your AI tool and run the install. Restart after and the coaching tools are ready.</p>
            <div class="install-grid">
              ${runtimeInstalls.map((r) => html`
                <div class="install-card">
                  <p class="install-label">${r.name}</p>
                  <pre
                    aria-label="${r.name} install command"
                    tabindex="0"
                  >
                    ${r.code}
                  </pre>
                </div>
              `)}
            </div>
          </div>
        </article>
        ${gettingStartedSteps.map((step, index) => html`
          <article class="timeline-card">
            <div class="timeline-marker">0${index + 2}</div>
            <div class="timeline-copy">
              <h3>${step.title}</h3>
              <p>${step.body}</p>
              ${step.isCode
                ? html`<pre>${step.code}</pre>`
                : html`<p class="timeline-examples">${step.code}</p>`}
            </div>
          </article>
        `)}
      </div>
    </section>

    <section class="section support-layout">
      <div class="section-heading compact">
        <div class="eyebrow">Support tools</div>
        <h2>The verification layer behind the advice.</h2>
      </div>
      <div class="support-grid">
        ${supportSkills.map((skill) => html`
          <article class="support-card">
            <h3>${skill.displayName}</h3>
            <p class="skill-slug">${skill.name}</p>
            <p>${skill.summary}</p>
            <span>${skill.emphasis}</span>
          </article>
        `)}
      </div>
    </section>

    <section class="section systems-layout" id="how-it-works">
      <div class="section-heading">
        <div class="eyebrow">How it works</div>
        <h2>One coaching engine, consistent across every tool.</h2>
      </div>
      <div class="systems-grid">
        <div class="systems-column">
          ${repoLayers.map((layer) => html`
            <article class="system-card">
              <h3>${layer.title}</h3>
              <p>${layer.body}</p>
            </article>
          `)}
        </div>
        <aside class="systems-aside">
          <div class="info-card">
            <p class="card-label">Damage and survival checks</p>
            <p>
              With complete inputs and the local browser helper available,
              damage, KO, and survival can be verified exactly. Speed stays
              assumption-framed unless a verified exact source confirms it.
            </p>
          </div>
          <div class="info-card">
            <p class="card-label">How quality is judged</p>
            <p>
              Coaching that sounds better is not automatically better. Fixed
              test cases and scoring rubrics exist so every change can be
              checked against concrete failure modes, not just tone.
            </p>
          </div>
        </aside>
      </div>
    </section>

    <section class="section principles-layout">
      <div class="section-heading compact">
        <div class="eyebrow">Project principles</div>
        <h2>Guardrails that keep the coaching useful.</h2>
      </div>
      <div class="principles-grid">
        ${principles.map((principle) => html`
          <article class="principle-card">
            <p>${principle}</p>
          </article>
        `)}
      </div>
    </section>

    <section class="section cta-section">
      <div class="cta-card">
        <div>
          <div class="eyebrow">Open source</div>
          <h2>Clone the repo, use the coaching tools, and help make them better.</h2>
        </div>
        <div class="cta-actions">
          <a
            class="button button-primary"
            href="https://github.com/NoahJenkins/vgc-coach"
            aria-label="Open the VGC Coach GitHub repository"
            target="_blank" rel="noreferrer"
          >
            Open on GitHub
          </a>
          <a
            class="button button-secondary"
            href="https://github.com/NoahJenkins/vgc-coach/blob/main/CONTRIBUTING.md"
            aria-label="Open the VGC Coach contribution guide on GitHub"
            target="_blank" rel="noreferrer"
          >
            Contribution guide
          </a>
        </div>
      </div>
    </section>
  </main>

  <footer class="site-footer">
    <div>
      <p class="footer-title">VGC Coach</p>
      <p class="footer-copy">
        An open-source Pokemon Champions coaching workspace built around
        shared coaching tools, quality-checked against real VGC scenarios.
      </p>
      <p class="footer-legal">
        Pokemon and related names are trademarks and copyright of Nintendo,
        1996-<span data-current-year>${new Date(now).getUTCFullYear()}</span>.
      </p>
    </div>
    <nav class="footer-links" aria-label="Footer">
      ${footerLinks.map((link) => html`
        <a href="${link.href}" target="_blank" rel="noreferrer">
          ${link.label}
        </a>
      `)}
    </nav>
  </footer>
  </div>
`;

  // Drop template indentation next to tags so inline elements gain no stray spaces.
  return page.markup.replace(/>\s*\n\s*/g, ">").replace(/\s*\n\s*</g, "<");
}
