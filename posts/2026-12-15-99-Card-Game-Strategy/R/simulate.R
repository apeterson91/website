# simulate.R -------------------------------------------------------------
# R side of the 99 study: call the Python simulator (python/py99) through
# reticulate, cache results to data/, and fit the summary models.
#
# Paths are relative to the post directory, which is the working directory
# when Quarto/knitr renders index.qmd.

library(reticulate)
library(dplyr)
library(tidyr)
library(tibble)

# ---- Python ---------------------------------------------------------------

#' Load the py99 package from python/.
#' py99 is pure standard library, so any Python 3.9+ works. reticulate
#' picks one up from RETICULATE_PYTHON or its default env.
#' TODO(Adam): pin the interpreter you want, e.g.
#'   reticulate::use_virtualenv("r-reticulate", required = TRUE)
load_py99 <- function(path = "python") {
  reticulate::import_from_path("py99", path = path, convert = TRUE)
}

#' py99 returns a columnar dict {column: list}; turn it into a tibble.
cols_to_tibble <- function(x) {
  tibble::as_tibble(lapply(x, unlist))
}

#' Run `expr` once and cache it as data/<name>.rds.
#'
#' The code of `expr` is saved alongside the result. If the code in the post
#' changes (say 80:99 becomes 85:99), the cache no longer matches and is
#' rebuilt. This only sees the *code*, not the values of variables it uses:
#' after changing a variable such as n_decks, or the Python engine, set
#' refresh = TRUE (or delete the .rds file) once.
cached <- function(name, expr, dir = "data", refresh = FALSE) {
  path <- file.path(dir, paste0(name, ".rds"))
  code <- paste(deparse(substitute(expr)), collapse = "\n")
  if (!refresh && file.exists(path)) {
    stored <- readRDS(path)
    if (identical(attr(stored, "cached_code"), code)) {
      return(stored)
    }
    message("Cache '", name, "' was built from different code; rebuilding.")
  }
  value <- force(expr)
  attr(value, "cached_code") <- code
  dir.create(dir, showWarnings = FALSE, recursive = TRUE)
  saveRDS(value, path)
  value
}

# ---- Simulations ------------------------------------------------------------

#' Heads-up round robin: every pair of strategies, n_decks decks, each deck
#' played with both seatings (so 2 * n_decks games per matchup).
run_round_robin <- function(py99, specs, n_decks, seed, rules = NULL) {
  py99$tournament$round_robin(as.list(specs), n_decks = as.integer(n_decks),
                              seed = as.integer(seed), rules = rules) |>
    cols_to_tibble()
}

#' Tune Threshold(tau): each tau plays head-to-head against each opponent.
run_threshold_sweep <- function(py99, taus, opponents, n_decks, seed, rules = NULL) {
  grid <- tidyr::expand_grid(tau = taus, opponent = opponents)
  purrr::pmap_dfr(grid, function(tau, opponent) {
    py99$tournament$head_to_head(paste0("threshold:", tau), opponent,
                                 n_decks = as.integer(n_decks),
                                 seed = as.integer(seed), rules = rules) |>
      cols_to_tibble() |>
      mutate(tau = tau, opponent = opponent)
  })
}

#' Multi-player tables. `specs` is one strategy per seat; every cyclic
#' rotation of the seating is played on each deck.
run_tables <- function(py99, specs, n_decks, seed, rules = NULL) {
  py99$tournament$tables(as.list(specs), n_decks = as.integer(n_decks),
                         seed = as.integer(seed), rules = rules) |>
    cols_to_tibble()
}

run_example_game <- function(py99, specs, seed, rules = NULL) {
  py99$tournament$example_game(as.list(specs), seed = as.integer(seed), rules = rules) |>
    cols_to_tibble()
}

# ---- Analytic results --------------------------------------------------------

#' Card table for Adam's rules, written out in R so the post shows the math
#' independently of the Python code (the two are checked against each other).
card_table <- function() {
  tibble(
    rank  = c("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"),
    kind  = c(rep("add", 12), "set"),
    value = c(1, 2, 3, 4, -5, 6, 7, 8, 0, -10, 0, 10, 99),
    n     = 4L
  )
}

#' Probability a random hand of `k` cards (from a full 52-card deck) has no
#' legal card when the total is `total`: C(n_bad, k) / C(52, k), where n_bad is
#' the number of cards that would push the total over 99.
stuck_probability <- function(total, k = 3, max_total = 99) {
  cards <- card_table()
  vapply(total, function(t) {
    new_total <- ifelse(cards$kind == "set", cards$value, t + cards$value)
    n_bad <- sum(cards$n[new_total > max_total])
    choose(n_bad, k) / choose(sum(cards$n), k)
  }, numeric(1))
}

# ---- Summaries ----------------------------------------------------------------

#' Win rate of A over B for every ordered pair, with a 95% Wald interval.
#' Each matchup appears once in the round robin; we add the mirrored row so
#' the heatmap is complete.
#'
#' Self-play (the diagonal) is different: a rule against itself wins half its
#' games by symmetry, so there `p` is the win rate of whoever plays first,
#' i.e. that rule's first-player advantage. `self_play` flags those cells.
win_matrix <- function(games) {
  g <- filter(games, !draw)
  diagonal <- g |>
    filter(strategy_a == strategy_b) |>
    group_by(strategy_a, strategy_b) |>
    summarise(wins = sum(a_won == a_first), n = n(), .groups = "drop")
  one_way <- g |>
    filter(strategy_a != strategy_b) |>
    group_by(strategy_a, strategy_b) |>
    summarise(wins = sum(a_won), n = n(), .groups = "drop")
  mirrored <- one_way |>
    # rename() swaps the two columns at once (transmute would evaluate them in
    # sequence and overwrite strategy_a before strategy_b reads it).
    rename(strategy_a = strategy_b, strategy_b = strategy_a) |>
    mutate(wins = n - wins)
  bind_rows(one_way, mirrored, diagonal) |>
    mutate(
      self_play = strategy_a == strategy_b,
      p  = wins / n,
      se = sqrt(p * (1 - p) / n),
      lo = p - 1.96 * se,
      hi = p + 1.96 * se
    )
}

#' Bradley-Terry model as a logistic regression.
#' Self-play games are kept: they add to the first-player estimate only.
#'
#' Each strategy i gets a strength beta_i (log scale) with
#'   logit P(i beats j) = beta_i - beta_j + gamma * (i went first - j went first)/2
#' so gamma is the first-player advantage on the log-odds scale. The reference
#' strategy is fixed at beta = 0 for identifiability.
#' (BradleyTerry2::BTm fits the same model; plain glm() keeps it transparent.)
fit_bradley_terry <- function(games, reference = "Random") {
  g <- filter(games, !draw)
  players <- sort(unique(c(g$strategy_a, g$strategy_b)))
  players <- c(reference, setdiff(players, reference))

  agg <- g |>
    group_by(strategy_a, strategy_b, a_first) |>
    summarise(wins = sum(a_won), losses = n() - sum(a_won), .groups = "drop")

  # Design matrix: +1 for A's column, -1 for B's column, reference dropped.
  X <- matrix(0, nrow(agg), length(players), dimnames = list(NULL, players))
  X[cbind(seq_len(nrow(agg)), match(agg$strategy_a, players))] <- 1
  X[cbind(seq_len(nrow(agg)), match(agg$strategy_b, players))] <- -1
  # Self-play rows have no strength contrast (beta_i - beta_i = 0); they only
  # inform the first-player term.
  X[agg$strategy_a == agg$strategy_b, ] <- 0
  X <- X[, -1, drop = FALSE]
  first <- ifelse(agg$a_first, 1, -1)

  fit <- glm(cbind(agg$wins, agg$losses) ~ 0 + X + first, family = binomial())
  est <- summary(fit)$coefficients

  # The first ncol(X) coefficients are the strengths, in column order (glm's
  # own names for them change when X has a single column, so go by position).
  k <- seq_len(ncol(X))
  strengths <- tibble(
    strategy = c(reference, colnames(X)),
    estimate = c(0, est[k, "Estimate"]),
    se       = c(0, est[k, "Std. Error"])
  ) |>
    mutate(lo = estimate - 1.96 * se, hi = estimate + 1.96 * se)

  list(
    fit = fit,
    strengths = strengths,
    first_player = est["first", , drop = FALSE]
  )
}
