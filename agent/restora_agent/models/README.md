# Paketlenmiş modeller

- `face_detection_yunet_2023mar.onnx`: YuNet yüz algılayıcı (OpenCV Zoo, MIT Lisansı, © 2020 Shiqi Yu).
  Kaynak: github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet
  SHA-256: 8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4
  Kullanım: `restora_agent/privacy.py`. Fotoğraflar modele gönderilmeden ve PDF'e konmadan önce yüzleri bulanıklaştırır.
- `text_detection_en_ppocrv3_2023may.onnx`: PP-OCRv3 metin algılayıcı (OpenCV Zoo, Apache 2.0, © PaddlePaddle Authors).
  Kaynak: github.com/opencv/opencv_zoo/tree/main/models/text_detection_ppocr
  SHA-256: 03f550c6b406fda8bf54bd8327815f6c7e2edd98cea02348c93d879254366587
  Kullanım: `privacy.py` plaka bulanıklaştırma. Metin kutuları plaka biçimine (en-boy, beyaz zemin + koyu yazı) göre süzülür.
