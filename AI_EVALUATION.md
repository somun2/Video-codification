# AI evaluation (Practice 2, exercise 9)

**Agent:** Claude Code (Claude Opus 5.5). The second AI of Seminar 2 is GPT-6 Luna, in GitHub Copilot.

The agent collected these cases from its own work, so read them with care: an agent does not see all its mistakes. The last section is for us.

## How many iterations?

| Task | Versions | What the first version had wrong |
| --- | --- | --- |
| S2: size of 4:4:4, 4:2:2, 4:2:0 | 2 | Wrong conclusion: 4:4:4 was the smallest file |
| S2: container with 4 tracks | 2 | Failed with 8 kHz audio |
| S2: motion vectors | 2 | FFmpeg crashed |
| S2: histogram by GPT-6 Luna | 2 | HTTP 500 in Docker |
| P2: converter with 4 codecs | 1 | Nothing found |
| P2: Codec Wars | 2 | Not a fair fight: VP8 used 37% more bits than we asked for |
| P2: HLS ladder | 1, and its test 2 | The test was wrong, not the code |
| P2: recording of the switching | 3 | The network limit was never applied |
| P2: refactor | 1 | Nothing found |

## Bugs and mistakes

**1. A test that expected too much (P2).** The agent wrote a test that says "a bigger rung has a bigger bitrate". It failed: `[759141, 912663, 516501]` is not sorted. The code was right. The test video is a simple gradient that does not need the bitrate, so the encoder does not use it. The test now checks that the segments exist and have the same durations.

**2. The wrong library (P2).** It copied the light build of `hls.js` into the project. That build cannot play a separate audio track, and our HLS has one. It saw this before running it and changed to the full build.

**3. A comment that explained the problem backwards (P2).** For VMAF it wrote that WebM rounds the times of the frames, so WebM files would get a wrong score. The measurement showed the opposite: the MP4 files got the wrong score, because the *reference* (Matroska) is the rounded one. The code was right and the explanation was wrong.

**4. An unfair comparison (P2).** Codec Wars must use the same bitrate. The agent only *asked* for the same bitrate: VP8 used 2050 kb/s and AV1 1643. The table looked good, and the agent only saw it because the table has a "real bitrate" column. With the same bits, the VMAF of VP8 fell from 77.8 to 70.8.

**5. Files that were never deleted (P2).** Every job kept a lossless copy of the clip, hundreds of MB. All the tests passed, because the test videos are tiny. It appeared with the real film.

**6. A demo that proved nothing, and a wrong explanation (P2).** The browser script that records the quality switching limited the network with a new DevTools session for every phase. The player stayed at 1080p for 28 s on "1.2 Mb/s" without stopping once, which is impossible for a 5 Mb/s stream. The agent first blamed the browser cache. A test showed no segment came from the cache, so that was wrong too. A second test found the cause: with a new session the limit is not applied (the player measured 29 Mb/s), with one session it falls to 360p.

**7. A crash (S2).** The first command for the motion vectors made FFmpeg crash with `double free or corruption`. See [Seminar 2](./seminar2/README.md#7-macroblocks-and-motion-vectors).

## When did it lie or get lost?

- **"It works", but only on one side.** GPT-6 Luna finished with "27 passed". That was true, but only without Docker. In Docker the endpoint gave HTTP 500 and 2 tests failed. See the [prompt battle](./seminar2/prompt_battle/README.md).
- **A believable explanation.** Mistake 3 above is the dangerous kind: the text sounded correct and no test can find it.
- **A demo that looks fine.** The first recording of the player had no error and showed a stream at 1080p. Only the log of the playing time showed that it could not be true.
- **Numbers that look fine.** In S2, 4:4:4 was smaller than 4:2:0. There was no error, only a result that makes no sense if you know the theory.

## Where it shined

**VMAF compared the wrong frames.** The usual command (`setpts=PTS-STARTPTS`) gives a score and no warning. The agent suspected the times of the frames and measured both ways, with 5 s at 1080p and 3000 kb/s ([data](./practice2/results/vmaf_pairing.txt)):

| File | Usual command | Frames numbered |
| --- | --- | --- |
| H.264 (MP4) | 82.2 | 90.6 |
| VP8 (WebM) | 91.1 | 91.1 |
| VP9 (WebM) | 91.7 | 91.7 |
| H.265 (MP4) | 85.6 | 94.5 |
| AV1 (MP4) | 86.3 | 95.1 |

With the usual command VP8 and VP9 win against H.265 and AV1, which is false.

**The refactor.** P1 had every image command twice. Now there is one copy, with 12% fewer lines and all the tests passing in Docker ([numbers](./practice2/README.md#8-refactor-with-ai)).

## What we learned

- Run the tests where the program really runs (Docker), not only where the agent works.
- A result without an error can be wrong. Compare it with the theory.
- Ask for the measurement, not for the explanation.

## Our opinion

> TODO (students): where did you have to correct the agent? What did you not understand in its code? Would you use it again?
