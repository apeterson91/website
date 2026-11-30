# plots.R ----------------------------------------------------------------
# ggplot2 helpers for the 99 post. Each takes a tidy tibble from simulate.R.
# TODO(Adam): restyle to match the other posts (theme, palette, font size).

library(ggplot2)

theme_99 <- function() {
  theme_minimal(base_size = 12) +
    theme(panel.grid.minor = element_blank(), legend.position = "bottom")
}

#' One game traced as the running total over turns, drawn with the actual
#' cards (see R/cards.R). Each card is in its suit colour; the tint behind it
#' shows which strategy played it. A bust card gets a red X; under elimination
#' play then carries on from the total before the bust card.
#' `card_size` is the card height in mm.
plot_example_game <- function(log, card_size = 11) {
  log <- dplyr::mutate(log,
    card_icon = card_icons(card),
    bg_icon   = card_icons(rep("card_bg", dplyr::n())),
    ink       = card_ink(card)
  )
  y_top <- max(105, max(log$total_after) + 6)  # room for the top cards
  ggplot(log, aes(turn, total_after)) +
    geom_hline(yintercept = 99, linetype = "dashed", colour = "grey50") +
    geom_step(data = dplyr::filter(log, !busted), direction = "hv", colour = "grey60") +
    # white card face, then a tint for the strategy that played it
    geom_icon(aes(icon = bg_icon), colour = "white", size = card_size, show.legend = FALSE) +
    geom_icon(aes(icon = bg_icon, colour = strategy), size = card_size, alpha = 0.3,
              show.legend = FALSE) +
    # the card itself, red or black by suit
    geom_icon(data = ~ dplyr::filter(.x, ink != "grey10"), aes(icon = card_icon),
              colour = "#c0392b", size = card_size, show.legend = FALSE) +
    geom_icon(data = ~ dplyr::filter(.x, ink == "grey10"), aes(icon = card_icon),
              colour = "grey10", size = card_size, show.legend = FALSE) +
    # bust cards
    geom_point(data = ~ dplyr::filter(.x, busted), shape = 4, stroke = 1.5,
               size = card_size * 0.8, colour = "#c0392b") +
    # invisible points that only feed the legend (icon legend keys come out blank)
    geom_point(aes(colour = strategy), shape = 15, size = 0, alpha = 0) +
    guides(colour = guide_legend(override.aes = list(size = 6, alpha = 0.4))) +
    scale_y_continuous(limits = c(min(0, min(log$total_after)), y_top)) +
    coord_cartesian(clip = "off") +
    labs(x = "Turn", y = "Running total", colour = "Card tint: who played it") +
    theme_99()
}

#' Analytic stuck curve with Monte Carlo points on top.
plot_stuck <- function(analytic, simulated) {
  ggplot(analytic, aes(total, p_stuck)) +
    geom_line() +
    geom_point(data = simulated, colour = "firebrick", size = 1.5) +
    scale_y_continuous(labels = scales::percent) +
    labs(x = "Running total", y = "P(no legal card in a 3-card hand)") +
    theme_99()
}

#' Heads-up win-rate heatmap: row strategy's win rate against column strategy.
#' Diagonal cells (self-play) show the first player's win rate instead, and
#' are outlined in black to set them apart.
plot_win_matrix <- function(wm, order = NULL) {
  if (!is.null(order)) {
    wm <- dplyr::mutate(wm,
                        strategy_a = factor(strategy_a, levels = order),
                        strategy_b = factor(strategy_b, levels = order))
  }
  ggplot(wm, aes(strategy_b, strategy_a, fill = p)) +
    geom_tile(colour = "white") +
    geom_tile(data = function(d) dplyr::filter(d, self_play),
              colour = "black", fill = NA, linewidth = 0.6) +
    geom_text(aes(label = scales::percent(p, accuracy = 1)), size = 3) +
    scale_fill_gradient2(midpoint = 0.5, low = "#2166ac", mid = "white",
                         high = "#b2182b", labels = scales::percent) +
    labs(x = "Opponent", y = "Strategy", fill = "Win rate") +
    theme_99() +
    theme(axis.text.x = element_text(angle = 30, hjust = 1),
          panel.grid = element_blank())
}

#' Bradley-Terry strengths with 95% intervals.
plot_bt <- function(strengths) {
  strengths |>
    dplyr::mutate(strategy = forcats::fct_reorder(strategy, estimate)) |>
    ggplot(aes(estimate, strategy)) +
    geom_vline(xintercept = 0, colour = "grey60") +
    geom_pointrange(aes(xmin = lo, xmax = hi)) +
    labs(x = "Bradley-Terry strength (log-odds vs. Random)", y = NULL) +
    theme_99()
}

#' Threshold(tau) win rate by tau, one line per opponent.
plot_threshold <- function(sweep) {
  sweep |>
    dplyr::filter(!draw) |>
    dplyr::group_by(tau, opponent) |>
    dplyr::summarise(p = mean(a_won), n = dplyr::n(), .groups = "drop") |>
    dplyr::mutate(se = sqrt(p * (1 - p) / n)) |>
    ggplot(aes(tau, p, colour = opponent, fill = opponent)) +
    geom_hline(yintercept = 0.5, colour = "grey60") +
    geom_ribbon(aes(ymin = p - 1.96 * se, ymax = p + 1.96 * se), alpha = 0.15, colour = NA) +
    geom_line() +
    scale_y_continuous(labels = scales::percent) +
    labs(x = expression(tau), y = expression("Win rate of Threshold(" * tau * ")"), colour = "Opponent",
         fill = "Opponent") +
    theme_99()
}

#' Distribution of game length by matchup.
plot_game_length <- function(games) {
  games |>
    dplyr::mutate(matchup = paste(strategy_a, "vs", strategy_b)) |>
    ggplot(aes(n_turns, forcats::fct_reorder(matchup, n_turns))) +
    geom_boxplot(outlier.size = 0.5) +
    labs(x = "Turns per game", y = NULL) +
    theme_99()
}

#' Finishing place (1 = last one standing) by strategy at multi-player tables.
plot_places <- function(tbl) {
  tbl |>
    dplyr::filter(!draw, place > 0) |>
    dplyr::count(strategy, place) |>
    dplyr::group_by(strategy) |>
    dplyr::mutate(share = n / sum(n)) |>
    dplyr::ungroup() |>
    ggplot(aes(factor(place), share, fill = strategy)) +
    geom_col(position = "dodge") +
    scale_y_continuous(labels = scales::percent) +
    labs(x = "Finishing place (1 = winner)", y = "Share of games", fill = NULL) +
    theme_99()
}
