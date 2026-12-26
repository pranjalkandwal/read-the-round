(function () {
  "use strict";

  const roles = {
    Controller: ["Astra", "Brimstone", "Clove", "Harbor", "Miks", "Omen", "Viper"],
    Duelist: ["Hush", "Iso", "Jett", "Neon", "Phoenix", "Raze", "Reyna", "Waylay", "Yoru"],
    Initiator: ["Breach", "Fade", "Gekko", "KAY/O", "Skye", "Sova", "Tejo"],
    Sentinel: ["Chamber", "Cypher", "Deadlock", "Killjoy", "Sage", "Veto", "Vyse"]
  };

  const roleByName = new Map(
    Object.entries(roles).flatMap(([role, names]) =>
      names.map(name => [name.toLowerCase(), role])
    )
  );

  const choices = ["A", "B", "C", "N"];
  const economies = ["all", "behind", "even", "ahead"];
  const panels = ["brief", "cases", "review"];
  const minimumReferenceSample = 8;
  const validCount = n => Number.isInteger(n) && n >= 0 && n <= 5;
  const validSample = n => Number.isSafeInteger(n) && n >= 0;
  const numberFormat = new Intl.NumberFormat("en-US");
  const svgNamespace = "http://www.w3.org/2000/svg";

  function roleLine(names) {
    if (!Array.isArray(names)) return "";
    const groups = Object.fromEntries(
      [...Object.keys(roles), "Unknown"].map(role => [role, []])
    );

    for (const name of names) {
      if (typeof name !== "string" || !name.trim()) continue;
      const role = roleByName.get(name.trim().toLowerCase()) || "Unknown";
      groups[role].push(name.trim());
    }

    return Object.entries(groups)
      .filter(([, agents]) => agents.length)
      .map(([role, agents]) => `${role}: ${agents.join(", ")}`)
      .join(" · ");
  }

  function equipmentLine(s) {
    const unavailable = "Equipment breakdown unavailable";
    if (!s || typeof s.profile !== "string" || !s.profile.trim()) return unavailable;

    const { riflesSnipers, otherPrimary, sidearmOnly, unknown } = s;
    const counts = [riflesSnipers, otherPrimary, sidearmOnly, unknown];
    if (!counts.every(validCount) || counts.reduce((a, b) => a + b, 0) !== 5) {
      return unavailable;
    }

    const parts = [
      s.profile.trim(),
      `Rifle/sniper ${riflesSnipers}`,
      `Other primary ${otherPrimary}`,
      `Sidearm-only ${sidearmOnly}`
    ];
    if (unknown > 0) parts.push(`Unknown ${unknown}`);
    return parts.join(" · ");
  }

  const byId = id => document.getElementById(id);
  const filterButtons = Array.from(document.querySelectorAll(".econ-btn[data-econ]"));
  const tabs = panels.map(name => byId(`tab-${name}`));

  let data;
  let scope = "all";
  let activePanel = "brief";
  let selectedId = null;
  let outcomeHidden = false;

  function element(tag, className, text, id) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    if (id) node.id = id;
    return node;
  }

  function button(label, className, handler, id) {
    const node = element("button", className, label, id);
    node.type = "button";
    node.addEventListener("click", handler);
    return node;
  }

  function announce(message) {
    byId("live-status").textContent = message;
  }

  function plural(n, singular, multiple = `${singular}s`) {
    return `${numberFormat.format(n)} ${n === 1 ? singular : multiple}`;
  }

  function list(items) {
    if (items.length < 2) return items.join("");
    if (items.length === 2) return items.join(" and ");
    return `${items.slice(0, -1).join(", ")}, and ${items[items.length - 1]}`;
  }

  function economyLabel(value) {
    return { all: "All loadouts", behind: "Lower", even: "Even", ahead: "Higher" }[value];
  }

  function outcomeLabel(value) {
    return value === "N" ? "No observed completed plant" : `Site ${value}`;
  }

  function categoryName(value) {
    return value === "N" ? `“${outcomeLabel(value)}”` : `site ${value}`;
  }

  function capitalize(text) {
    return text.charAt(0).toUpperCase() + text.slice(1);
  }

  function observed(drill) {
    return drill.reveal.outcome;
  }

  function emptyDistribution() {
    return {
      sample: 0,
      counts: Object.fromEntries(choices.map(key => [key, 0]))
    };
  }

  function validDistribution(value) {
    return Boolean(
      value &&
      validSample(value.sample) &&
      value.counts &&
      choices.every(key => validSample(value.counts[key])) &&
      choices.reduce((sum, key) => sum + value.counts[key], 0) === value.sample
    );
  }

  function validatePayload(payload) {
    if (
      !payload ||
      payload.schemaVersion !== 2 ||
      !["synthetic", "licensed-local"].includes(payload.mode) ||
      typeof payload.team !== "string" ||
      typeof payload.map !== "string" ||
      !payload.provenance ||
      !validDistribution(payload.scout?.overall) ||
      !Array.isArray(payload.scout.byEconomy) ||
      !Array.isArray(payload.drills)
    ) {
      throw new Error("Invalid tactical data");
    }

    const buckets = new Set();
    for (const entry of payload.scout.byEconomy) {
      if (
        !validDistribution(entry) ||
        !economies.slice(1).includes(entry.bucket) ||
        buckets.has(entry.bucket)
      ) {
        throw new Error("Invalid economy distribution");
      }
      buckets.add(entry.bucket);
    }

    const ids = new Set();
    for (const drill of payload.drills) {
      if (
        !drill ||
        drill.id === undefined ||
        drill.id === null ||
        ids.has(String(drill.id)) ||
        !drill.context ||
        !economies.slice(1).includes(drill.context.economy) ||
        !drill.reveal ||
        !choices.includes(observed(drill))
      ) {
        throw new Error("Invalid selected case");
      }
      ids.add(String(drill.id));
    }

    return payload;
  }

  function earlierDistribution(economy) {
    if (economy === "all") return data.scout.overall;
    return data.scout.byEconomy.find(entry => entry.bucket === economy) ||
      emptyDistribution();
  }

  function selectedCases() {
    return scope === "all"
      ? data.drills
      : data.drills.filter(drill => drill.context.economy === scope);
  }

  function observedDistribution(drills) {
    const result = emptyDistribution();
    for (const drill of drills) {
      result.counts[observed(drill)] += 1;
      result.sample += 1;
    }
    return result;
  }

  function ranking(distribution) {
    if (!distribution.sample) {
      return { top: [], count: 0, next: [], nextCount: 0 };
    }

    const { counts } = distribution;
    const count = Math.max(...choices.map(key => counts[key]));
    const top = choices.filter(key => counts[key] === count);
    const remaining = choices.filter(key => counts[key] < count);
    const nextCount = remaining.length
      ? Math.max(...remaining.map(key => counts[key]))
      : 0;

    return {
      top,
      count,
      next: remaining.filter(key => counts[key] === nextCount),
      nextCount
    };
  }

  function referenceFor(economy, prior) {
    const same = earlierDistribution(economy);
    const useSame = economy !== "all" && same.sample >= minimumReferenceSample;
    const basis = useSame ? "same economy" : "all attacks";
    const source = useSame ? same : data.scout.overall;

    const usePrior = validDistribution(prior) &&
      prior.basis === basis &&
      prior.sample === source.sample &&
      choices.every(key => prior.counts[key] === source.counts[key]);

    const distribution = usePrior ? prior : source;
    return {
      distribution,
      basis,
      economy,
      ...ranking(distribution)
    };
  }

  function caseReference(drill) {
    return referenceFor(drill.context.economy, drill.prior);
  }

  function referenceMatch(drill, reference) {
    if (!reference.top.length) return null;
    return reference.top.includes(observed(drill));
  }

  function referenceTitle(reference) {
    const { top, count, distribution } = reference;
    if (!top.length) return "No earlier reference available";

    const names = list(top.map(outcomeLabel));
    const fraction = `${count} of ${distribution.sample}`;
    return top.length === 1
      ? `${names} · ${fraction}`
      : `${names} tied · ${fraction} each`;
  }

  function outcomeMarker(value) {
    const marker = element("span", "site-label site-" + value.toLowerCase());
    const dot = element("span", "site-dot");
    dot.setAttribute("aria-hidden", "true");
    marker.append(dot, document.createTextNode(outcomeLabel(value)));
    return marker;
  }

  function referenceLabel(reference, tag = "p", className = "insight-detail") {
    const node = element(tag, className);
    if (!reference.top.length) {
      node.textContent = referenceTitle(reference);
      return node;
    }
    reference.top.forEach((key, index) => {
      if (index) node.append(document.createTextNode(index === reference.top.length - 1 ? " and " : ", "));
      node.append(outcomeMarker(key));
    });
    const fraction = reference.count + " of " + reference.distribution.sample;
    node.append(document.createTextNode(reference.top.length === 1
      ? " \u00b7 " + fraction : " tied \u00b7 " + fraction + " each"));
    return node;
  }

  function referenceBasis(reference) {
    const sample = plural(reference.distribution.sample, "earlier attack");
    if (reference.basis === "same economy") {
      return `Same loadout group (${economyLabel(reference.economy)}) · ${sample}`;
    }
    const basis = `All loadouts · ${sample}`;
    if (reference.economy === "all") return basis;
    return `${basis}. Fallback because the ${economyLabel(reference.economy).toLowerCase()} group has fewer than ${minimumReferenceSample} earlier attacks.`;
  }

  function referenceRule() {
    return `The reference uses the most frequent earlier outcome or outcomes. A case uses its loadout group when it has at least ${minimumReferenceSample} earlier attacks. Otherwise it uses all earlier attacks. This threshold does not guarantee reliability.`;
  }

  function matchTag(drill, reference, compact = false) {
    const matched = referenceMatch(drill, reference);
    const full = matched === null ? "No reference available" : matched
      ? (reference.top.length > 1 ? "Matched a tied reference outcome" : "Matched the reference")
      : "Differed from the reference";
    const label = compact ? (matched === null ? "No reference" : matched ? "Matched" : "Differed") : full;
    const node = element("span", "tag", label);
    if (compact) {
      node.setAttribute("aria-label", full);
      node.title = full;
    }
    return node;
  }

  function panel(title, className = "panel") {
    const node = element("section", className);
    node.append(element("h3", "panel-title", title));
    return node;
  }

  function details(summary) {
    const node = element("details", "details");
    node.append(element("summary", "", summary));
    return node;
  }

  function distributionChart(distribution, label, id) {
    const chart = element("div", "chart", undefined, id);
    chart.setAttribute("role", "group");
    chart.setAttribute("aria-label", label);

    const { sample, counts } = distribution;
    const { top } = ranking(distribution);

    for (const key of choices) {
      const count = counts[key];
      const percent = sample ? count * 100 / sample : 0;
      const row = element(
        "div",
        `chart-row site-${key.toLowerCase()}${top.includes(key) ? " is-top" : ""}`
      );
      row.dataset.outcome = key;
      row.dataset.count = String(count);

      const name = element("span", "chart-label", outcomeLabel(key));

      const track = document.createElementNS(svgNamespace, "svg");
      track.setAttribute("class", "chart-track");
      track.setAttribute("width", "100%");
      track.setAttribute("height", "10");
      track.setAttribute("aria-hidden", "true");
      track.setAttribute("focusable", "false");

      const fill = document.createElementNS(svgNamespace, "rect");
      fill.setAttribute("class", "chart-fill");
      fill.setAttribute("x", "0");
      fill.setAttribute("y", "0");
      fill.setAttribute("width", `${percent}%`);
      fill.setAttribute("height", "100%");
      track.append(fill);

      const value = element(
        "span",
        "chart-count",
        sample
          ? `${count} of ${sample} (${Math.round(percent)}%)`
          : "0 of 0"
      );

      row.append(name, track, value);
      chart.append(row);
    }

    return chart;
  }

  function briefing(distribution) {
    const { sample } = distribution;
    const { top, count, next, nextCount } = ranking(distribution);

    if (!sample) {
      return {
        headline: "No earlier attacks in this group.",
        detail: "There is no leading outcome for this selection."
      };
    }

    if (sample === 1) {
      return {
        headline: `${outcomeLabel(top[0])} (1 of 1).`,
        detail: "There was only one earlier attack. All other outcome counts are zero."
      };
    }

    const names = capitalize(list(top.map(categoryName)));
    const gap = count - nextCount;
    const headline = top.length > 1
      ? `${names} tied at ${count} of ${sample} each.`
      : `${names} was most common (${count} of ${sample}).`;

    if (!next.length) {
      return { headline, detail: "All four outcomes had the same count." };
    }

    const runners = capitalize(list(next.map(categoryName)));
    const frequency = `${nextCount}${next.length > 1 ? " each" : ""}`;
    const detail = nextCount === 0
      ? `All other outcomes had a count of 0, a gap of ${plural(gap, "attack")}.`
      : `${runners} followed with ${frequency}, a gap of ${plural(gap, "attack")}.`;

    return { headline, detail };
  }

  function provenanceDetails() {
    const source = data.provenance;
    const node = details("Source and method");
    node.classList.add("source");
    const items = element("ul", "comp-list");

    function sourceLine(label, series, rounds) {
      const parts = [];
      if (validSample(series)) parts.push(plural(series, "series", "series"));
      if (validSample(rounds)) parts.push(plural(rounds, "round"));
      if (parts.length) {
        items.append(element("li", "", `${label} · ${parts.join(" · ")}`));
      }
    }

    sourceLine("Earlier sample", source.trainingSeries, source.trainingRounds);
    sourceLine("Held-out sample", source.holdoutSeries, source.holdoutRounds);

    if (validSample(source.excluded)) {
      items.append(element("li", "", `Excluded rounds · ${source.excluded}`));
    }

    node.append(items);

    if (data.mode === "synthetic") {
      node.append(
        element("p", "subtle", "Synthetic demonstration. All teams, rounds and statistics are fictional.")
      );
    }

    const notes = [
      "Each eligible attack counts once, including N (no observed completed plant). N does not establish a failed site attack.",
      "Plant areas are estimates from historical planter snapshots. Map layouts may vary across patches.",
      "Opening groups are coarse estimates at barrier drop. They cannot establish exact positions, intent or rotations.",
      referenceRule(),
      "Even means team totals differ by 5,000 or less.",
      "Selected cases come from later held-out series and appear in chronological order. Review includes outcomes hidden in Cases.",
      "Loadout groups compare the attacking and defending teams’ total equipment values. Historical counts do not establish causality or prescribe tactical calls."
    ];
    node.append(...notes.map(text => element("p", "subtle", text)));

    return node;
  }

  function renderBrief() {
    const body = byId("brief-body");
    const distribution = earlierDistribution(scope);
    const drills = selectedCases();
    const insight = briefing(distribution);
    const reference = referenceFor(scope);

    const finding = element("header", "insight-card");
    const copy = element("div");
    copy.append(
      element("h2", "insight-title", insight.headline, "brief-insight"),
      element("p", "insight-detail", insight.detail)
    );

    const grid = element("div", "brief-grid");
    const distributionPanel = panel(`Earlier attack outcomes · ${distribution.sample}`);
    distributionPanel.append(
      distributionChart(distribution, "Earlier attack outcomes", "brief-counts")
    );

    const referencePanel = panel("Historical reference", "panel reference");
    referencePanel.append(
      referenceLabel(reference),
      element("p", "insight-meta", referenceBasis(reference))
    );

    const guidance = scope === "all"
      ? `Each case uses its own loadout group when it has at least ${minimumReferenceSample} earlier attacks.`
      : "The reference uses the most frequent earlier outcome, including any ties.";
    referencePanel.append(element("p", "evidence-note", guidance));
    grid.append(distributionPanel, referencePanel);

    const actions = element("div", "action-row brief-actions");
    const start = button(
      "Review cases",
      "btn-primary",
      () => activatePanel("cases", true),
      "start-cases"
    );
    start.disabled = drills.length === 0;
    actions.append(start);
    if (start.disabled) {
      actions.append(element("span", "subtle", "No selected cases in this group."));
    }

    finding.append(copy);
    body.replaceChildren(finding, grid, actions, provenanceDetails());
  }

  function pairValues(values, format) {
    if (
      !Array.isArray(values) ||
      values.length !== 2 ||
      !values.every(validSample)
    ) {
      return ["Unavailable", "Unavailable"];
    }
    return values.map(format);
  }

  function contextNode(drill) {
    const context = drill.context;
    const node = element("div", "panel matchup");
    const table = element("table", "case-context", undefined, "case-context");
    table.append(element("caption", "sr-only", "Round score and team loadout totals"));
    const header = table.createTHead().insertRow();
    for (const label of ["Team", "Score", "Loadout"]) {
      const cell = element("th", "", label);
      cell.scope = "col";
      header.append(cell);
    }

    const scores = pairValues(context.score, String);
    const totals = pairValues(context.loadout, n => numberFormat.format(n));
    const body = table.createTBody();
    const sides = [["Attackers", data.team], ["Defenders", context.opponent]];
    sides.forEach(([side, team], index) => {
      const row = body.insertRow();
      const name = element("th");
      name.scope = "row";
      name.append(element("span", "subtle", side), team || "Unavailable");
      const total = element("td", "", totals[index]);
      row.append(name, element("td", "", scores[index]), total);
    });
    node.append(element("h3", "matchup-heading", "Loadout \u00b7 " + economyLabel(context.economy), "loadout-group"), table);
    return node;
  }

  function openingPanel(context) {
    const node = panel("Estimated groups at barrier drop");
    const grid = element("div", "opening-grid", undefined, "case-opening");

    for (const key of ["A", "B", "C", "Other"]) {
      const count = context.opening?.[key];
      const available = validCount(count);
      const siteClass = key === "Other" ? "site-n" : `site-${key.toLowerCase()}`;
      const cell = element("div", `opening-cell ${siteClass}`);

      cell.append(
        element("span", "chart-label", key),
        element(
          "span",
          "opening-count",
          available ? plural(count, "player") : "Unavailable"
        )
      );

      const dots = element("div", "dot-row");
      dots.setAttribute("aria-hidden", "true");

      if (available) {
        for (let i = 0; i < count; i += 1) {
          dots.append(element("span", "player-dot"));
        }
      }

      cell.append(dots);
      grid.append(cell);
    }

    node.append(grid);
    return node;
  }

  function teamDetails(context) {
    const node = element("div", "teams");

    const lineups = details("Lineups by role");
    lineups.open = true;
    const lineupList = element("ul", "comp-list");
    const equipment = details("Detailed equipment");
    const equipmentList = element("ul", "comp-list");

    const teams = [
      [data.team, context.agents, context.equipment?.own],
      [context.opponent, context.enemyAgents, context.equipment?.enemy]
    ];

    for (const [team, agents, items] of teams) {
      const lineup = element("li");
      lineup.append(
        element("strong", "", team),
        element("p", "", roleLine(agents) || "Lineup unavailable")
      );
      lineupList.append(lineup);

      const breakdown = element("li");
      breakdown.append(
        element("strong", "", team),
        element("p", "", equipmentLine(items))
      );
      equipmentList.append(breakdown);
    }

    lineups.append(lineupList);
    equipment.append(
      equipmentList,
      element("p", "subtle", "Owned-item counts describe equipment at the opening of the round.")
    );

    node.append(lineups, equipment);
    return node;
  }

  function caseReferenceNode(reference) {
    const node = panel("Historical reference", "reference");
    node.id = "case-reference";
    node.append(
      referenceLabel(reference),
      element("p", "insight-meta", referenceBasis(reference))
    );
    return node;
  }

  function outcomeNode(drill, reference) {
    const result = element("section", "evidence-card", undefined, "case-result");
    const reveal = drill.reveal;
    const outcome = observed(drill);

    result.hidden = outcomeHidden;
    result.append(
      element("p", "outcome-large site-" + outcome.toLowerCase(), outcomeLabel(outcome)),
      matchTag(drill, reference)
    );

    if (outcome !== "N") {
      const hasTime = Number.isFinite(reveal.seconds) && reveal.seconds >= 0;
      result.append(
        element(
          "p",
          "evidence-note",
          hasTime
            ? `Completed plant ${reveal.seconds} seconds after barrier drop.`
            : "Plant time unavailable."
        )
      );
    } else {
      result.append(
        element("p", "evidence-note", "No site is assigned to this outcome.")
      );
    }

    if (typeof reveal.won === "boolean") {
      const winner = reveal.won ? data.team : drill.context.opponent;
      result.append(element("p", "evidence-note", `${winner} won the round.`));
    }

    if (typeof reveal.explanation === "string" && reveal.explanation.trim()) {
      const explanation = details("Evidence detail");
      explanation.append(element("p", "evidence-note", reveal.explanation.trim()));
      result.append(explanation);
    }

    return result;
  }

  function evidencePanel(drill) {
    const node = element("div", "panel comparison");
    const reference = caseReference(drill);
    const result = outcomeNode(drill, reference);
    const controls = element("div", "comparison-head");

    const toggle = button(
      outcomeHidden ? "Reveal outcome" : "Hide outcome",
      "btn-secondary",
      () => {
        outcomeHidden = !outcomeHidden;
        result.hidden = outcomeHidden;
        toggle.textContent = outcomeHidden ? "Reveal outcome" : "Hide outcome";
        toggle.setAttribute("aria-expanded", String(!outcomeHidden));
        announce(outcomeHidden ? "Outcome hidden." : "Outcome revealed.");
      },
      "toggle-outcome"
    );

    toggle.setAttribute("aria-controls", "case-result");
    toggle.setAttribute("aria-expanded", String(!outcomeHidden));
    controls.append(element("h3", "panel-title", "Observed outcome"), toggle);

    node.append(controls, result, caseReferenceNode(reference));
    return node;
  }

  function synchronizeSelection(drills) {
    if (!drills.length) return;

    if (!drills.some(drill => drill.id === selectedId)) {
      selectedId = drills[0].id;
      outcomeHidden = false;
    }
  }

  function moveCase(offset) {
    const drills = selectedCases();
    const index = drills.findIndex(drill => drill.id === selectedId);
    const next = drills[index + offset];
    if (!next) return;

    selectedId = next.id;
    outcomeHidden = false;
    renderCases();

    const preferred = byId(offset < 0 ? "prev-case" : "next-case");
    const alternate = byId(offset < 0 ? "next-case" : "prev-case");
    const target = preferred.disabled ? alternate : preferred;
    if (target && !target.disabled) target.focus();

    announce(
      `Case ${index + offset + 1} of ${drills.length}. ${next.context.opponent}, round ${next.context.round}.`
    );
  }

  function renderCases() {
    const body = byId("case-body");
    const drills = selectedCases();
    synchronizeSelection(drills);

    if (!drills.length) {
      const empty = element("div", "empty-state");
      empty.append(
        element("h2", "section-title", "No matching cases"),
        element("p", "subtle", "0 selected cases in this group", "case-position")
      );
      body.replaceChildren(empty, provenanceDetails());
      return;
    }

    const index = drills.findIndex(drill => drill.id === selectedId);
    const drill = drills[index];
    const context = drill.context;
    const top = element("header", "case-top");
    const title = element("div");
    title.append(
      element("p", "page-kicker", `Case ${index + 1} of ${drills.length}`, "case-position"),
      element("h2", "case-title", `Round ${context.round}`)
    );

    const grid = element("div", "case-grid");
    grid.append(contextNode(drill), evidencePanel(drill), openingPanel(context));

    const actions = element("div", "action-row");
    const previous = button("Previous", "btn-secondary", () => moveCase(-1), "prev-case");
    const next = button("Next", "btn-primary", () => moveCase(1), "next-case");

    previous.disabled = index === 0;
    next.disabled = index === drills.length - 1;
    actions.append(previous, next);

    top.append(title, actions);
    body.replaceChildren(top, grid, teamDetails(context), provenanceDetails());
  }

  function returnToCase(id) {
    const drill = selectedCases().find(item => item.id === id);
    if (!drill) return;

    if (selectedId !== drill.id) {
      selectedId = drill.id;
      outcomeHidden = false;
    }

    renderCases();
    activatePanel("cases", true);
    announce(`${drill.context.opponent}, round ${drill.context.round}.`);
  }

  function reviewSummary(drills) {
    const summary = element("section", "review-summary", undefined, "review-summary");
    const references = drills.map(caseReference);
    const matches = drills.map((drill, index) =>
      referenceMatch(drill, references[index])
    );
    const comparable = matches.filter(value => value !== null).length;
    const matched = matches.filter(value => value === true).length;

    let headline;
    if (!drills.length) {
      headline = "No selected cases match this scope.";
    } else if (!comparable) {
      headline = "No earlier reference is available for these selected cases.";
    } else if (comparable === drills.length) {
      headline = `Reference matched ${matched} of ${plural(drills.length, "selected case")}.`;
    } else {
      headline = `Reference matched ${matched} of ${plural(comparable, "selected case")} with an earlier reference.`;
    }

    summary.append(element("h2", "insight-title", headline));

    const notes = [];
    if (comparable) {
      notes.push("A match means the observed outcome was among the most frequent in that case's earlier sample, including ties.");
    }
    if (comparable < drills.length) {
      notes.push(plural(drills.length - comparable, "selected case") + " without an earlier reference.");
    }
    if (drills.length) {
      notes.push(drills.length === 1
        ? "One selected round from a held-out series."
        : "Selected held-out cases do not represent all later attacks.");
    }
    if (notes.length) summary.append(element("p", "insight-detail", notes.join(" ")));

    return summary;
  }

  function reviewTable(drills) {
    const wrapper = element("div", "table-scroll");
    wrapper.tabIndex = 0;
    wrapper.setAttribute("role", "region");
    wrapper.setAttribute("aria-label", "Selected case evidence table");

    const table = element("table", "review-table", undefined, "review-table");
    table.append(
      element("caption", "sr-only", `Selected later cases · ${economyLabel(scope)}`)
    );

    const head = element("thead");
    const labels = element("tr");

    for (const label of ["Case", "Opponent", "Observed", "Attacker loadout", "Historical reference", "Comparison"]) {
      const column = element("th", "", label);
      column.scope = "col";
      labels.append(column);
    }

    head.append(labels);
    const body = element("tbody");

    drills.forEach((drill, index) => {
      const context = drill.context;
      const reference = caseReference(drill);
      const row = element("tr");
      row.dataset.caseId = String(drill.id);

      const metadata = element("th");
      metadata.scope = "row";
      metadata.append(
        element("span", "", context.opponent),
        element("div", "subtle", `Round ${context.round}`)
      );

      const outcome = element("td");
      outcome.append(outcomeMarker(observed(drill)));
      const prior = element("td");
      prior.append(
        referenceLabel(reference, "span", "reference-label"),
        element("div", "subtle", referenceBasis(reference))
      );

      const comparison = element("td");
      comparison.append(matchTag(drill, reference, true));

      const action = element("td");
      const open = button(
        `Case ${index + 1}`,
        "link-btn",
        () => returnToCase(drill.id)
      );
      open.setAttribute(
        "aria-label",
        `Open case ${index + 1}, ${context.opponent}, round ${context.round}`
      );
      action.append(open);

      row.append(
        action,
        metadata,
        outcome,
        element("td", "", economyLabel(context.economy)),
        prior,
        comparison
      );
      body.append(row);
    });

    table.append(head, body);
    wrapper.append(table);
    return wrapper;
  }

  function renderReview() {
    const body = byId("review-body");
    const drills = selectedCases();
    const earlier = earlierDistribution(scope);
    const later = observedDistribution(drills);

    const grid = element("div", "review-grid");
    const earlierPanel = panel(`Earlier attacks · ${earlier.sample}`);
    const laterPanel = panel(`Selected later cases · ${later.sample}`);

    earlierPanel.append(distributionChart(earlier, "Earlier attacks in this scope"));
    laterPanel.append(distributionChart(later, "Selected later cases in this scope"));

    if (!earlier.sample) {
      earlierPanel.append(element("p", "subtle", "No earlier attacks in this scope."));
    }
    if (!later.sample) {
      laterPanel.append(element("p", "subtle", "No selected later cases in this scope."));
    }

    grid.append(earlierPanel, laterPanel);

    const contents = [reviewSummary(drills), grid];

    if (drills.length) {
      const heading = element("div", "table-heading");
      heading.append(
        element("h3", "panel-title", "Selected cases in chronological order"),
        element("p", "subtle scroll-hint", "Scroll across the table to compare references.")
      );
      contents.push(heading, reviewTable(drills));
    }

    body.replaceChildren(...contents, provenanceDetails());
  }

  function renderScope() {
    const drills = selectedCases();
    const earlier = earlierDistribution(scope);

    synchronizeSelection(drills);

    for (const filter of filterButtons) {
      filter.setAttribute("aria-pressed", String(filter.dataset.econ === scope));
    }

    byId("scope-summary").textContent =
      `${economyLabel(scope)} · ${plural(earlier.sample, "earlier attack")} · ${plural(drills.length, "selected case")}`;

    renderBrief();
    renderCases();
    renderReview();
  }

  function activatePanel(name, focusTab = false) {
    if (!panels.includes(name)) return;
    activePanel = name;

    panels.forEach((panelName, index) => {
      const selected = panelName === activePanel;
      const tab = tabs[index];
      const content = byId(panelName);

      tab.setAttribute("role", "tab");
      tab.setAttribute("aria-selected", String(selected));
      tab.setAttribute("aria-controls", panelName);
      tab.tabIndex = selected ? 0 : -1;

      content.setAttribute("role", "tabpanel");
      content.setAttribute("aria-labelledby", tab.id);
      content.hidden = !selected;
      content.tabIndex = 0;
    });

    if (focusTab) byId(`tab-${name}`).focus();
  }

  function bindControls() {
    tabs.forEach((tab, index) => {
      tab.type = "button";
      tab.addEventListener("click", () => activatePanel(panels[index]));

      tab.addEventListener("keydown", event => {
        if (event.altKey || event.ctrlKey || event.metaKey) return;

        let target;
        switch (event.key) {
          case "ArrowRight":
            target = (index + 1) % tabs.length;
            break;
          case "ArrowLeft":
            target = (index + tabs.length - 1) % tabs.length;
            break;
          case "Home":
            target = 0;
            break;
          case "End":
            target = tabs.length - 1;
            break;
          default:
            return;
        }

        event.preventDefault();
        activatePanel(panels[target], true);
      });
    });

    for (const filter of filterButtons) {
      filter.type = "button";
      filter.setAttribute("aria-pressed", String(filter.dataset.econ === scope));

      filter.addEventListener("click", () => {
        const nextScope = filter.dataset.econ;
        if (!economies.includes(nextScope) || nextScope === scope) return;

        scope = nextScope;

        if (data) {
          renderScope();
          announce(byId("scope-summary").textContent);
        } else {
          for (const item of filterButtons) {
            item.setAttribute("aria-pressed", String(item.dataset.econ === scope));
          }
        }
      });
    }

    activatePanel(activePanel);
  }

  async function initialize() {
    const app = byId("app");
    const error = byId("load-error");

    bindControls();
    error.hidden = true;
    app.setAttribute("aria-busy", "true");

    try {
      const response = await fetch('/api/tactical', {headers:{Accept:'application/json'}});
      if (!response.ok) throw new Error("Tactical data unavailable");

      data = validatePayload(await response.json());

      byId("context-line").textContent = `${data.team} · ${data.map}`;
      byId("mode-badge").textContent = data.mode === "synthetic"
        ? "Synthetic demonstration"
        : "Licensed local evidence";

      renderScope();
      activatePanel(activePanel);
    } catch {
      data = undefined;
      error.textContent = "The historical evidence could not be loaded. Check the local tactical data and reload the page.";
      error.hidden = false;
      byId("scope-summary").textContent = "Sample unavailable";
      announce(error.textContent);
    } finally {
      app.setAttribute("aria-busy", "false");
    }
  }

  initialize();
})();