args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 2 || !args[[1]] %in% c("baseline", "candidate")) {
  stop("Usage: Rscript export.R baseline|candidate OUTPUT_DIRECTORY")
}

p95 <- if (args[[1]] == "baseline") c(100, 240) else c(112, 248)
results <- data.frame(route = c("summary", "export"), p95_ms = p95)
dir.create(args[[2]], recursive = TRUE, showWarnings = FALSE)
write.csv(
  results,
  file.path(args[[2]], "latency.csv"),
  row.names = FALSE,
  fileEncoding = "UTF-8"
)
