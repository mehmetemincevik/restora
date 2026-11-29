# RESTORA mobil

Expo SDK 58 ve Expo Router ile yazılmış saha uygulaması.

```powershell
npm install
npx expo start
npm run typecheck
```

Telefonda Expo Go ile QR kodu okutun. API adresi uygulamanın Ayarlar ekranından girilir (bilgisayarın yerel ağ IP'si ve 3000 portu).

Ekranlar `src/app/` altında: giriş, proje listesi, yeni proje, proje (fotoğraf, çizim, ekip), analiz (ilerleme, iki onay, PDF), rölöveye işleme, kullanıcılar ve ayarlar. Tüm API çağrıları `src/api.ts` içinde.

Yeni paket eklerken `npx expo install <paket>` kullanın; SDK ile uyumlu sürümü seçer.
