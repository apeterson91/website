# cards.R ----------------------------------------------------------------
# Playing-card icons for the example-game plots, drawn with icons + ggicons
# (ggicons needs ggplot2 >= 4.0).
#
# None of the icon sets that the icons package ships has playing cards, so we
# draw our own: 52 small SVG card faces (border, rank, suit) plus a solid card
# shape used as a coloured background. ggicons draws each icon in a single
# colour with one fill rule, so every SVG here uses only plain (nonzero) fills:
# the border is an outer rounded rectangle with an inner one wound the other
# way, which leaves a hole.

library(icons)
library(ggicons)

CARD_RANKS <- c("A", 2:10, "J", "Q", "K")
CARD_SUITS <- c(C = "♣", D = "♦", H = "♥", S = "♠")

.card_outline <- "M6 1 H44 A5 5 0 0 1 49 6 V64 A5 5 0 0 1 44 69 H6 A5 5 0 0 1 1 64 V6 A5 5 0 0 1 6 1 Z"
.card_hole    <- "M7 4 A3 3 0 0 0 4 7 V63 A3 3 0 0 0 7 66 H43 A3 3 0 0 0 46 63 V7 A3 3 0 0 0 43 4 Z"

#' Write the card SVGs to `dir` (once) and return them as an icons icon set.
#' Files are named like the card labels from py99: "KD", "10H", plus "card_bg".
card_icon_set <- function(dir = file.path(tempdir(), "card-icons")) {
  if (!file.exists(file.path(dir, "card_bg.svg"))) {
    dir.create(dir, showWarnings = FALSE, recursive = TRUE)
    for (r in CARD_RANKS) for (s in names(CARD_SUITS)) {
      svg <- sprintf(paste0(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 50 70">',
        '<path d="%s %s"/>',
        '<text x="25" y="33" font-family="Helvetica" font-weight="bold" ',
        'font-size="%d" text-anchor="middle">%s</text>',
        '<text x="25" y="62" font-family="Apple Symbols, Helvetica" ',
        'font-size="34" text-anchor="middle">%s</text>',
        '</svg>'),
        .card_outline, .card_hole, if (r == "10") 24 else 30, r, CARD_SUITS[[s]])
      writeLines(svg, file.path(dir, paste0(r, s, ".svg")), useBytes = TRUE)
    }
    writeLines(paste0('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 50 70">',
                      '<path d="', .card_outline, '"/></svg>'),
               file.path(dir, "card_bg.svg"))
  }
  icons::icon_set(dir)
}

#' Icon vector for a character vector of card labels ("KD", "10H", "card_bg").
card_icons <- function(ids, set = card_icon_set()) {
  # icon_set only supports `$`, and labels such as "10H" aren't syntactic names.
  do.call(c, lapply(ids, function(k) do.call(`$`, list(set, k))))
}

#' Red for diamonds and hearts, near-black for clubs and spades.
card_ink <- function(ids) {
  ifelse(substr(ids, nchar(ids), nchar(ids)) %in% c("D", "H"), "#c0392b", "grey10")
}
