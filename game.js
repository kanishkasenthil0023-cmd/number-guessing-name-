/**
 * Frontend controller for the Number Guessing Game.
 * Communicates with the Flask API and handles sound effects, validation, and UI state.
 */

(() => {
  "use strict";

  const MIN_NUMBER = 1;
  const MAX_NUMBER = 100;
  const WHOLE_NUMBER_RE = /^[+-]?\d+$/;

  const ICONS = {
    neutral:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>',
    too_low:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="19" x2="12" y2="5"/><polyline points="5 12 12 5 19 12"/></svg>',
    too_high:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="5" x2="12" y2="19"/><polyline points="19 12 12 19 5 12"/></svg>',
    error:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>',
    win:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6"/><path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18"/><path d="M4 22h16"/><path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22"/><path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22"/><path d="M18 2H6v7a6 6 0 0 0 12 0V2Z"/></svg>',
    loss:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M16 16s-1.5-2-4-2-4 2-4 2"/><line x1="9" y1="9" x2="9.01" y2="9"/><line x1="15" y1="9" x2="15.01" y2="9"/></svg>',
  };

  class SoundManager {
    constructor() {
      this.muted = localStorage.getItem("ngg_muted") === "true";
      this.ctx = null;
    }

    ensureContext() {
      if (this.muted) return null;
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return null;
      if (!this.ctx) {
        this.ctx = new AudioCtx();
      }
      if (this.ctx.state === "suspended") {
        this.ctx.resume().catch(() => {});
      }
      return this.ctx;
    }

    playTone(freq, duration, type = "sine", delay = 0, gainPeak = 0.14) {
      const ctx = this.ensureContext();
      if (!ctx) return;

      const start = ctx.currentTime + delay;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();

      osc.type = type;
      osc.frequency.setValueAtTime(freq, start);

      gain.gain.setValueAtTime(0.0001, start);
      gain.gain.exponentialRampToValueAtTime(gainPeak, start + 0.015);
      gain.gain.exponentialRampToValueAtTime(0.0001, start + duration);

      osc.connect(gain);
      gain.connect(ctx.destination);

      osc.start(start);
      osc.stop(start + duration + 0.02);
    }

    playTooLow() {
      this.playTone(392, 0.12, "triangle", 0, 0.12);
      this.playTone(523.25, 0.16, "triangle", 0.09, 0.12);
    }

    playTooHigh() {
      this.playTone(523.25, 0.12, "triangle", 0, 0.12);
      this.playTone(392, 0.16, "triangle", 0.09, 0.12);
    }

    playHint() {
      this.playTone(587.33, 0.14, "sine", 0, 0.1);
      this.playTone(783.99, 0.18, "sine", 0.08, 0.1);
    }

    playError() {
      this.playTone(220, 0.14, "sawtooth", 0, 0.08);
    }

    playWin() {
      this.playTone(523.25, 0.14, "triangle", 0, 0.16);
      this.playTone(659.25, 0.14, "triangle", 0.11, 0.16);
      this.playTone(783.99, 0.16, "triangle", 0.22, 0.16);
      this.playTone(1046.5, 0.34, "triangle", 0.34, 0.18);
    }

    playGameOver() {
      this.playTone(349.23, 0.22, "sawtooth", 0, 0.11);
      this.playTone(293.66, 0.24, "sawtooth", 0.18, 0.11);
      this.playTone(220.0, 0.4, "sawtooth", 0.36, 0.12);
    }

    toggleMute() {
      this.muted = !this.muted;
      localStorage.setItem("ngg_muted", String(this.muted));
      return this.muted;
    }
  }

  const sound = new SoundManager();
  let currentState = null;
  let isBusy = false;
  let bannerTimer = null;

  const dom = {
    soundToggleBtn: document.getElementById("sound-toggle-btn"),
    soundToggleLabel: document.getElementById("sound-toggle-label"),
    iconSoundOn: document.querySelector(".icon-sound-on"),
    iconSoundOff: document.querySelector(".icon-sound-off"),
    resetGameBtn: document.getElementById("reset-game-btn"),
    resultResetBtn: document.getElementById("result-reset-btn"),
    globalBanner: document.getElementById("global-banner"),

    statTotalScore: document.getElementById("stat-total-score"),
    statCurrentRound: document.getElementById("stat-current-round"),
    statRoundsPlayed: document.getElementById("stat-rounds-played"),
    statRoundsWon: document.getElementById("stat-rounds-won"),
    statRoundsLost: document.getElementById("stat-rounds-lost"),

    homeView: document.getElementById("home-view"),
    playView: document.getElementById("play-view"),
    resultView: document.getElementById("result-view"),

    startGameBtn: document.getElementById("start-game-btn"),
    playRoundNumber: document.getElementById("play-round-number"),
    attemptsRemaining: document.getElementById("attempts-remaining"),
    attemptsMax: document.getElementById("attempts-max"),
    attemptsProgressbar: document.getElementById("attempts-progressbar"),
    attemptsProgressFill: document.getElementById("attempts-progress-fill"),
    attemptPips: document.getElementById("attempt-pips"),

    feedbackBanner: document.getElementById("feedback-banner"),
    feedbackIcon: document.getElementById("feedback-icon"),
    feedbackText: document.getElementById("feedback-text"),

    guessForm: document.getElementById("guess-form"),
    guessInput: document.getElementById("guess-input"),
    submitGuessBtn: document.getElementById("submit-guess-btn"),

    hintBtn: document.getElementById("hint-btn"),
    hintBtnLabel: document.getElementById("hint-btn-label"),
    hintsList: document.getElementById("hints-list"),

    guessCountPill: document.getElementById("guess-count-pill"),
    guessHistoryEmpty: document.getElementById("guess-history-empty"),
    guessHistoryList: document.getElementById("guess-history-list"),

    resultHero: document.getElementById("result-hero"),
    resultIcon: document.getElementById("result-icon"),
    resultTitle: document.getElementById("result-title"),
    resultSubtitle: document.getElementById("result-subtitle"),
    resultSecretNumber: document.getElementById("result-secret-number"),
    resultAttemptsUsed: document.getElementById("result-attempts-used"),
    resultPointsEarned: document.getElementById("result-points-earned"),
    resultOverallScore: document.getElementById("result-overall-score"),
    resultGuessList: document.getElementById("result-guess-list"),
    playAgainBtn: document.getElementById("play-again-btn"),

    recentRoundsCount: document.getElementById("recent-rounds-count"),
    recentRoundsEmpty: document.getElementById("recent-rounds-empty"),
    recentRoundsTableWrap: document.getElementById("recent-rounds-table-wrap"),
    recentRoundsTbody: document.getElementById("recent-rounds-tbody"),
  };

  function updateSoundButton() {
    const muted = sound.muted;
    dom.soundToggleBtn.setAttribute("aria-pressed", String(muted));
    dom.soundToggleBtn.setAttribute(
      "aria-label",
      muted ? "Unmute sound effects" : "Mute sound effects"
    );
    dom.soundToggleLabel.textContent = muted ? "Muted" : "Sound On";
    dom.iconSoundOn.toggleAttribute("hidden", muted);
    dom.iconSoundOff.toggleAttribute("hidden", !muted);
  }

  function showGlobalBanner(message) {
    dom.globalBanner.textContent = message;
    dom.globalBanner.hidden = false;
    if (bannerTimer) {
      clearTimeout(bannerTimer);
    }
    bannerTimer = setTimeout(() => {
      dom.globalBanner.hidden = true;
    }, 4000);
  }

  function setFeedback(type, message) {
    dom.feedbackBanner.className = `feedback-banner feedback-${type}`;
    dom.feedbackIcon.innerHTML = ICONS[type] || ICONS.neutral;
    dom.feedbackText.textContent = message;

    if (type === "error") {
      dom.feedbackBanner.classList.remove("shake");
      void dom.feedbackBanner.offsetWidth;
      dom.feedbackBanner.classList.add("shake");
    }
  }

  function setBusy(busy) {
    isBusy = busy;
    dom.startGameBtn.disabled = busy;
    dom.submitGuessBtn.disabled = busy;
    dom.playAgainBtn.disabled = busy;
    dom.resetGameBtn.disabled = busy;
    dom.resultResetBtn.disabled = busy;
    if (busy) {
      dom.hintBtn.disabled = true;
    } else if (currentState && currentState.round) {
      dom.hintBtn.disabled =
        currentState.round.hints_used >= currentState.round.max_hints;
    }
  }

  async function apiRequest(url, options = {}) {
    const response = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    const data = await response.json();
    if (!response.ok) {
      const error = new Error(data.error || "Something went wrong.");
      error.status = response.status;
      throw error;
    }
    return data;
  }

  function formatFeedbackLabel(feedback) {
    if (feedback === "too_low") return "Too Low";
    if (feedback === "too_high") return "Too High";
    return "Correct";
  }

  function buildGuessListItem(item) {
    const li = document.createElement("li");
    li.className = "guess-item";

    const left = document.createElement("div");
    left.className = "guess-item-left";

    const attemptTag = document.createElement("span");
    attemptTag.className = "attempt-tag";
    attemptTag.textContent = `#${item.attempt_number}`;

    const guessVal = document.createElement("strong");
    guessVal.className = "guess-number";
    guessVal.textContent = String(item.guess);

    left.append(attemptTag, guessVal);

    const badge = document.createElement("span");
    badge.className = `guess-badge guess-badge-${item.feedback}`;
    badge.textContent = formatFeedbackLabel(item.feedback);

    li.append(left, badge);
    return li;
  }

  function renderStats(stats) {
    dom.statTotalScore.textContent = String(stats.total_score);
    dom.statCurrentRound.textContent = String(stats.current_round);
    dom.statRoundsPlayed.textContent = String(stats.rounds_played);
    dom.statRoundsWon.textContent = String(stats.rounds_won);
    dom.statRoundsLost.textContent = String(stats.rounds_lost);
  }

  function renderRecentRounds(recentRounds) {
    const count = recentRounds.length;
    dom.recentRoundsCount.textContent = `${count} ${count === 1 ? "round" : "rounds"}`;

    if (count === 0) {
      dom.recentRoundsEmpty.hidden = false;
      dom.recentRoundsTableWrap.hidden = true;
      dom.recentRoundsTbody.replaceChildren();
      return;
    }

    dom.recentRoundsEmpty.hidden = true;
    dom.recentRoundsTableWrap.hidden = false;

    const rows = recentRounds.map((round) => {
      const tr = document.createElement("tr");

      const tdRound = document.createElement("td");
      tdRound.textContent = `#${round.round_number}`;

      const tdStatus = document.createElement("td");
      const pill = document.createElement("span");
      pill.className = `guess-badge ${
        round.status === "won" ? "guess-badge-correct" : "guess-badge-too_high"
      }`;
      pill.textContent = round.status === "won" ? "Won" : "Lost";
      tdStatus.append(pill);

      const tdSecret = document.createElement("td");
      tdSecret.textContent = String(round.secret_number);

      const tdAttempts = document.createElement("td");
      tdAttempts.textContent = `${round.attempts_used}/${round.max_attempts}`;

      const tdPoints = document.createElement("td");
      tdPoints.textContent = `+${round.score_awarded}`;

      tr.append(tdRound, tdStatus, tdSecret, tdAttempts, tdPoints);
      return tr;
    });

    dom.recentRoundsTbody.replaceChildren(...rows);
  }

  function renderProgress(attemptsUsed, maxAttempts) {
    const remaining = Math.max(0, maxAttempts - attemptsUsed);
    const percent = Math.round((remaining / maxAttempts) * 100);

    dom.attemptsProgressbar.setAttribute("aria-valuemax", String(maxAttempts));
    dom.attemptsProgressbar.setAttribute("aria-valuenow", String(remaining));
    dom.attemptsProgressFill.style.width = `${percent}%`;
    dom.attemptsProgressFill.classList.toggle("is-warning", remaining <= 2);

    const pips = [];
    for (let i = 0; i < maxAttempts; i += 1) {
      const pip = document.createElement("span");
      pip.className = i < remaining ? "attempt-pip" : "attempt-pip is-used";
      pips.push(pip);
    }
    dom.attemptPips.replaceChildren(...pips);
  }

  function renderActiveRound(round, lastFeedbackMessage) {
    dom.playRoundNumber.textContent = String(round.round_number);
    dom.attemptsRemaining.textContent = String(round.attempts_remaining);
    dom.attemptsMax.textContent = String(round.max_attempts);
    renderProgress(round.attempts_used, round.max_attempts);

    const hintsLeft = Math.max(0, round.max_hints - round.hints_used);
    dom.hintBtn.disabled = hintsLeft === 0;
    dom.hintBtnLabel.textContent =
      hintsLeft > 0 ? `Get Hint (${hintsLeft} left)` : "No Hints Left";

    if (round.hints.length > 0) {
      const hintItems = round.hints.map((text) => {
        const li = document.createElement("li");
        li.textContent = text;
        return li;
      });
      dom.hintsList.replaceChildren(...hintItems);
      dom.hintsList.hidden = false;
    } else {
      dom.hintsList.replaceChildren();
      dom.hintsList.hidden = true;
    }

    const guesses = round.guesses || [];
    dom.guessCountPill.textContent = `${guesses.length} ${
      guesses.length === 1 ? "guess" : "guesses"
    }`;

    if (guesses.length === 0) {
      dom.guessHistoryEmpty.hidden = false;
      dom.guessHistoryList.hidden = true;
      dom.guessHistoryList.replaceChildren();
      if (!lastFeedbackMessage) {
        setFeedback(
          "neutral",
          "Enter a whole number between 1 and 100 to make your first guess!"
        );
      }
    } else {
      dom.guessHistoryEmpty.hidden = true;
      dom.guessHistoryList.hidden = false;
      const items = [...guesses].reverse().map(buildGuessListItem);
      dom.guessHistoryList.replaceChildren(...items);

      if (!lastFeedbackMessage) {
        const latest = guesses[guesses.length - 1];
        const msg =
          latest.feedback === "too_low"
            ? "Too Low! Try a Higher Number."
            : "Too High! Try a Lower Number.";
        setFeedback(latest.feedback, msg);
      }
    }
  }

  function renderResultScreen(round, stats) {
    const isWin = round.status === "won";
    dom.resultHero.className = `result-hero ${isWin ? "is-win" : "is-loss"}`;
    dom.resultIcon.innerHTML = isWin ? ICONS.win : ICONS.loss;
    dom.resultTitle.textContent = isWin
      ? "Congratulations! You Guessed the Correct Number!"
      : "Game Over! Better Luck Next Time.";
    dom.resultSubtitle.textContent = isWin
      ? `Round #${round.round_number} Cleared in ${round.attempts_used} ${
          round.attempts_used === 1 ? "attempt" : "attempts"
        }!`
      : `Round #${round.round_number} Ended — You used all ${round.max_attempts} attempts.`;

    dom.resultSecretNumber.textContent = String(round.secret_number);
    dom.resultAttemptsUsed.textContent = `${round.attempts_used} / ${round.max_attempts}`;
    dom.resultPointsEarned.textContent = `+${round.score_awarded}`;
    dom.resultOverallScore.textContent = String(stats.total_score);

    const summaryItems = (round.guesses || []).map(buildGuessListItem);
    dom.resultGuessList.replaceChildren(...summaryItems);
  }

  function renderState(state, options = {}) {
    currentState = state;
    renderStats(state.stats);
    renderRecentRounds(state.recent_rounds || []);

    const round = state.round;
    if (!round) {
      dom.homeView.hidden = false;
      dom.playView.hidden = true;
      dom.resultView.hidden = true;
      return;
    }

    if (round.status === "active") {
      dom.homeView.hidden = true;
      dom.playView.hidden = false;
      dom.resultView.hidden = true;
      renderActiveRound(round, options.preserveFeedback);
      if (options.focusInput) {
        dom.guessInput.focus();
      }
      return;
    }

    dom.homeView.hidden = true;
    dom.playView.hidden = true;
    dom.resultView.hidden = false;
    renderResultScreen(round, state.stats);
  }

  function validateGuessClient(rawValue) {
    const trimmed = rawValue.trim();
    if (!trimmed) {
      return { valid: false, error: "Please enter a guess before submitting." };
    }
    if (!WHOLE_NUMBER_RE.test(trimmed)) {
      return {
        valid: false,
        error: "Invalid input! Please enter a whole number between 1 and 100.",
      };
    }
    const parsed = Number.parseInt(trimmed, 10);
    if (Number.isNaN(parsed) || parsed < MIN_NUMBER || parsed > MAX_NUMBER) {
      return {
        valid: false,
        error: `Out of range! Please enter a number between ${MIN_NUMBER} and ${MAX_NUMBER}.`,
      };
    }
    const guesses = (currentState && currentState.round && currentState.round.guesses) || [];
    if (guesses.some((item) => item.guess === parsed)) {
      return {
        valid: false,
        error: `You already guessed ${parsed} in this round! Try a different number.`,
      };
    }
    return { valid: true, value: parsed };
  }

  async function handleStartRound() {
    if (isBusy) return;
    setBusy(true);
    try {
      const state = await apiRequest("/api/game/start", { method: "POST" });
      dom.guessInput.value = "";
      dom.guessInput.removeAttribute("aria-invalid");
      renderState(state, { focusInput: true });
    } catch (err) {
      showGlobalBanner(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleGuessSubmit(event) {
    event.preventDefault();
    if (isBusy) return;

    const validation = validateGuessClient(dom.guessInput.value);
    if (!validation.valid) {
      dom.guessInput.setAttribute("aria-invalid", "true");
      setFeedback("error", validation.error);
      sound.playError();
      dom.guessInput.focus();
      return;
    }

    dom.guessInput.removeAttribute("aria-invalid");
    setBusy(true);

    try {
      const data = await apiRequest("/api/game/guess", {
        method: "POST",
        body: JSON.stringify({ guess: validation.value }),
      });

      dom.guessInput.value = "";
      renderState(data.state, {
        preserveFeedback: true,
        focusInput: data.round_status === "active",
      });

      if (data.round_status === "won") {
        sound.playWin();
      } else if (data.round_status === "lost") {
        sound.playGameOver();
      } else if (data.feedback === "too_low") {
        setFeedback("too_low", data.message);
        sound.playTooLow();
      } else if (data.feedback === "too_high") {
        setFeedback("too_high", data.message);
        sound.playTooHigh();
      }
    } catch (err) {
      dom.guessInput.setAttribute("aria-invalid", "true");
      setFeedback("error", err.message);
      sound.playError();
      dom.guessInput.focus();
    } finally {
      setBusy(false);
    }
  }

  async function handleHintRequest() {
    if (isBusy) return;
    setBusy(true);
    try {
      const data = await apiRequest("/api/game/hint", { method: "POST" });
      renderState(data.state, { preserveFeedback: true, focusInput: true });
      sound.playHint();
    } catch (err) {
      setFeedback("error", err.message);
      sound.playError();
    } finally {
      setBusy(false);
    }
  }

  async function handleResetGame() {
    if (isBusy) return;
    setBusy(true);
    try {
      const data = await apiRequest("/api/game/reset", { method: "POST" });
      dom.guessInput.value = "";
      dom.guessInput.removeAttribute("aria-invalid");
      renderState(data.state);
      showGlobalBanner(data.message || "Game reset! Score and history cleared.");
    } catch (err) {
      showGlobalBanner(err.message);
    } finally {
      setBusy(false);
    }
  }

  function bindEvents() {
    dom.soundToggleBtn.addEventListener("click", () => {
      sound.toggleMute();
      updateSoundButton();
    });

    dom.startGameBtn.addEventListener("click", handleStartRound);
    dom.playAgainBtn.addEventListener("click", handleStartRound);
    dom.resetGameBtn.addEventListener("click", handleResetGame);
    dom.resultResetBtn.addEventListener("click", handleResetGame);
    dom.hintBtn.addEventListener("click", handleHintRequest);
    dom.guessForm.addEventListener("submit", handleGuessSubmit);

    dom.guessInput.addEventListener("input", () => {
      dom.guessInput.removeAttribute("aria-invalid");
    });

    dom.guessInput.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && event.isComposing) {
        event.preventDefault();
      }
    });
  }

  async function init() {
    updateSoundButton();
    bindEvents();
    try {
      const state = await apiRequest("/api/game/state");
      renderState(state);
    } catch (err) {
      showGlobalBanner("Unable to load game state. Please refresh the page.");
    }
  }

  init();
})();
