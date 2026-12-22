# Video-codification  
Task1:  
<img width="1093" height="610" alt="Captura de pantalla 2026-11-29 213652" src="https://github.com/user-attachments/assets/dee3efa2-5eb5-4d63-9afc-b17cca097d56" />
<img width="1109" height="621" alt="Captura de pantalla 2026-11-29 213727" src="https://github.com/user-attachments/assets/33e8407a-8330-49a0-b23d-3f58a964c786" />

Task2:  
when inputting an rgb value of 255 100 50 and doing rgb->yuv->rgb we get this  
[134.26500000000001, 84.59, 195.205]  
[244.91964000000002, 100.039515, 50.10249000000002]  

the rgb output is not exactly the same because of the rounding to 3 decimals in 0.257 * color[0]
  
Task3:  
yuv444p	786.432 kb 
yuv422p	524.288 kb  
yuv420p	393.216 kb  
yuv411p	393.216 kb  
 
When blurring the chroma I don't notice anything, but blurring the luma is very obvious.  
<img width="1344" height="448" alt="image" src="https://github.com/user-attachments/assets/874e64d5-2680-489f-8620-d2101759503a" />  
  
with the chroma blurred you only notice a bit of color bleeding at the edges of the petals, but with the luma blurred the whole image is out of focus  
  
jpeg and every video codec do this because our eyes are much more sensitive to brightness than to color, so the color can be stored at lower resolution and nobody notices, saving a lot of space  
  
Task4:  
resize() calls ffmpeg with scale=iw/N:ih/N and -sws_flags. The default algorithm is bicubic  
  
to compare I scaled the 1/2, 1/4 and 1/8 images back to 896x896 and computed the psnr with the original   
  
algorithm	1/2	1/4	1/8  
bicubic 	34.65	29.33	25.19  
neighbor	30.91	27.44	23.99  
bilinear	33.07	28.40	24.24  
lanczos	    35.03	29.52	25.40  
  
lanczos is slightly better than bicubic, neighbor is the worst (pixelated edges)  
  
Task5:  
with a matrix 0..63 we get 0, 1, 8, 16, 9, 2, 3, 10, 17, 24, etc  
  
why: it goes from low to high frequencies, so after quantization the zeros end up together at the end, which is perfect for rle  
  
task6:  
dct written as a matrix multiplication, quantization with the standard luminance table and the libjpeg quality formula. Block of a petal with spots:  
  
quality	non-zero coefficients  
90	43 / 64  
50	17 / 64  
10	5 / 64  
 
when the quality goes down the high frequencies become 0 first because the table has bigger values there  
with very low quality only the first coefficients are left, so the blocks become flat and you see the blocking  
  
Task8:  
gray image -> 8x8 blocks -> DCT -> quantization -> zigzag -> rle and back. Raw size is 896x896 = 802816 bytes  
  
mini jpeg q10 44414 rle pairs 30.82 dB  
mini jpeg q50 93146 rle pairs 37.24 dB  
mini jpeg q90 194484 rle pairs 44.15 dB  
  
it works and the psnr is similar to ffmpeg, but our size is in rle pairs, and each pair needs at least 1-2 bytes, so ffmpeg gets much smaller files  
  
ffmpeg -i orchid_gray.png -qmax 255 -q:v 255 hardest.jpg  

19901 bytes, psnr 25.9 dB  
only the DC of each block is left, so the image is a mosaic of 8x8 squares. It can't get much smaller because every block still has to store something  
  
Task9:  
the dwt class uses pywavelets with bior4.4  
subbands, ll top left, hl top right, lh bottom left, hh bottom right:  
<img width="904" height="904" alt="image" src="https://github.com/user-attachments/assets/22584341-4c4d-4ad6-ae54-8185a8a9b251" />

  
ll is a small version of the image and the other ones only have edges and are mostly zeros  that's why it compresses well  
  
battle: both at around 46 kB (I tried different -q:v for jpeg2000 until the size matched):  
  
ffmpeg -i orchid.png -q:v 31 battle.jpg  
ffmpeg -i orchid.png -c:v jpeg2000 -pix_fmt yuv420p -q:v 13 battle.jp2  
ffmpeg -i battle.jpg -i orchid.png -lavfi psnr -f null -  
ffmpeg -i battle.jpg -i orchid.png -lavfi ssim -f null -  
  
jpeg 46449 B 33.65 dB 0.906  
jpeg2000 45735 B 37.69 dB 0.963  
  
Original / jpeg / jpeg2000:  
<img width="1440" height="480" alt="image" src="https://github.com/user-attachments/assets/30b67f50-0180-462b-868b-4e55b5381ff7" />

  
  
jpeg2000 wins clearly in jpeg you can see the 8x8 blocks especially in the red parts  
jpeg2000 has no blocks, it's just a bit blurry with some ringing near the edges  
  
  
why is everyone still using jpeg: because jpeg is supported everywhere and it's fast and simple, jpeg2000 is much slower and more complex, had patent problems at the beginning and browsers never really supported it. At normal qualities jpeg is good enough, so there was no reason to change.  
  

## Practice 1 — JPEG as a Service (Dockerized FastAPI + FFmpeg)

The containerized API, Docker Compose stack, Mermaid architecture diagram, test instructions, and `curl` examples live in the Practice 1 folder:

- **[Practice 1 README (`practice1/README.md`)](./practice1/README.md)** — Architecture diagram, setup, tests, and API usage
- **[AI Prompt Log (`PROMPTS.md`)](./PROMPTS.md)** — Prompts, manual fixes, and verification for Exercises 1–10
- **[Infrastructure Review (`AI_REVIEW.md`)](./AI_REVIEW.md)** — Docker/Compose review and before/after image sizes
- **[Security Hardening (`AI_ATTACKS.md`)](./AI_ATTACKS.md)** — Live attack suite results and fix commits

## Seminar 2 — MPEG-4 Lab

New video endpoints in the Practice 1 API: resolution, chroma subsampling, video info, MP4 tracks, macroblocks and motion vectors, YUV histogram and GOP.

- **[Seminar 2 report (`seminar2/README.md`)](./seminar2/README.md)** — Setup, endpoints, results and evidence for Exercises 1–10
- **[AI context (`AI_CONTEXT.md`)](./AI_CONTEXT.md)** — What an AI agent must know about this repo
- **[AI Prompt Log (`PROMPTS.md`)](./PROMPTS.md#seminar-2--ai-agent-log)** — Prompts and agent log

## Practice 2 — Codec Wars & the Monster API

Codec converter (VP8, VP9, H.265, AV1), Codec Wars with VMAF, encoding ladder, HLS streaming, a web page, and the AI pipeline. The code is in `practice1/`.

- **[Practice 2 report (`practice2/README.md`)](./practice2/README.md)** — How to run it, results and evidence for Exercises 1–10
- **[Codec Wars (Exercise 3)](./practice2/README.md#3-codec-wars)** — Table, chart and our trade-off analysis
- **[Encoding ladder (Exercise 4)](./practice2/README.md#4-encoding-ladder)** and **[HLS streaming (Exercise 5)](./practice2/README.md#5-stream-it)** — The ladder, its justification and the player switching quality
- **[Web page (Exercise 6)](./practice2/README.md#6-gui)** — Served by the API at <http://localhost:8000>
- **[AI pipeline (Exercise 7)](./practice2/README.md#7-ai-pipeline)** — Issue, pull request with the AI review, and our decision
- **[Refactor metrics (Exercise 8)](./practice2/README.md#8-refactor-with-ai)** — `git diff --stat`, lines of code, complexity and coverage
- **[AI evaluation (Exercise 9, `AI_EVALUATION.md`)](./AI_EVALUATION.md)** — Where the agent shined and where it failed
- **[Final video (Exercise 10)](https://drive.google.com/file/d/1l6i0wjfKho-ZjSFvO5m9nC3wYx3EfApF/view?usp=sharing)** — The monster API in 3 minutes, and our [reflection](./practice2/README.md#10-the-final-video)
- **[AI context (`AI_CONTEXT.md`)](./AI_CONTEXT.md)** and **[agent log (`PROMPTS.md`)](./PROMPTS.md#practice-2--ai-agent-log)** — The improved agent setup and its prompts
