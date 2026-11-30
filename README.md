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

