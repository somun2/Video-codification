# AI review

I used Claude for this.

## Prompts

1. "Do a code review of first_seminar.py. Tell me bugs and things that could be improved."
2. "Write unit tests with pytest for each class and method in first_seminar.py"

## Suggestions

| Suggestion | Accepted / rejected | Why |
|---|---|---|
| The ffmpeg calls in `resize()` don't check if ffmpeg failed | Rejected | If it fails I see the error in the console, it's enough for this |
| The mini-JPEG in task 8 only works if the image size is a multiple of 8, add padding | Rejected | I cropped the image to 896x896 before, so it's not needed |
| The rle() method should split runs of more than 15 zeros with (15, 0) like real JPEG | Rejected | JPEG does it because it stores the run in 4 bits, we don't code to bits so any run is fine |
| Use scipy's dct instead of writing it | Rejected | Writing it ourselves gives extra points |
| Code the DC as a difference with the previous block like JPEG | Rejected | Not asked, but I mention it in the README as one reason why ffmpeg is smaller |
| Add docstrings and type hints | Rejected | It's a short script, the comments are enough |
| Use a fixed path instead of repeating the image path | Rejected | I prefer seeing the path where it's used |

## Tests

9 tests in `tests/test_first_seminar.py`, all pass.

Whose fault is it if a test fails? None failed, but the round trip test needs a tolerance (`atol=0.5`) because rgb->yuv->rgb doesn't give exactly the same values (task 2). If the test expected the exact values it would fail, and it would be the test's fault, not the code's.
