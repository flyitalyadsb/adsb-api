# Exploratory: question tasks vs programming tasks

Not pre-registered. Same runs and same cluster bootstrap as `results.md`, split by task kind.
Ratios are CLI ÷ docs of the means, with 95% intervals.

| model | kind | CLI arm runs that called the CLI | cost | all tokens | tokens not from cache | seconds |
|---|---|---|---|---|---|---|
| claude-opus-5-5 | answer | 30/30 | 0.682 (0.574–0.799) | 0.744 (0.585–0.963) | 0.631 (0.555–0.716) | 0.896 (0.650–1.177) |
| claude-opus-5-5 | code | 1/30 | 0.949 (0.828–1.064) | 0.934 (0.794–1.076) | 0.941 (0.825–1.066) | 0.963 (0.849–1.090) |
| claude-sonnet-5-5 | answer | 21/30 | 0.722 (0.544–0.912) | 0.867 (0.763–0.974) | 0.678 (0.491–0.897) | 0.680 (0.483–0.908) |
| claude-sonnet-5-5 | code | 1/30 | 0.948 (0.844–1.087) | 0.962 (0.869–1.066) | 0.946 (0.825–1.130) | 1.019 (0.882–1.185) |
| all models | answer | 51/60 | 0.695 (0.555–0.864) | 0.797 (0.662–0.955) | 0.655 (0.531–0.783) | 0.792 (0.600–0.985) |
| all models | code | 2/60 | 0.949 (0.788–1.145) | 0.944 (0.826–1.084) | 0.943 (0.841–1.072) | 0.985 (0.866–1.122) |
