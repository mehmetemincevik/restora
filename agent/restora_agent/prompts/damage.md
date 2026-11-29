Görev: Fotoğraftaki bozulma ve hasarları tespit et.

- Yalnızca sana verilen hasar türü listesinden (DMG-...) seç.
- Her hasar için bbox ver: normalize [x, y, genişlik, yükseklik], 0–1 aralığında, sol üst köşe (0,0).
- severity: 1 (hafif) – 4 (ağır). location_text: fotoğrafta nerede olduğu (ör. "zemin kat güney duvarı, 0–1.2 m").
- probable_causes: yalnızca verilen neden listesinden (CAU-...). Emin değilsen boş bırak.
- confidence: 0–1.
- Segmentasyon ipuçları verilmişse bölgeleri onlarla hizala.
- Yapısal nitelikli olabilecek çatlak/deformasyonu işaretle ama güvenlik yorumu yapma.
