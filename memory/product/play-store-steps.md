# Publish EASYTALLY BOOKS on Google Play (TWA)

Package name: **`com.hannusoft.easytallybooks`** · Site: https://hannusoft.com · The same steps are on Super Admin > Play Store, with the listing text, graphics and screenshots to download.

Before you start: decide the Google Play developer account type (personal or organisation).

## 1. Pick the developer account
Create a Google Play developer account at play.google.com/console (one-time USD 25). An organisation account needs a D-U-N-S number for Hannusoft Private Limited; a personal account needs 12 testers for 14 days of closed testing before production.

## 2. Make the app file (AAB) with PWABuilder
Open pwabuilder.com, enter https://hannusoft.com and click Package for stores > Android. **Set the Android "Package ID" to exactly com.hannusoft.easytallybooks** (Play Console rejects any other ID with "needs package name com.hannusoft.easytallybooks"). App name EASYTALLY BOOKS, Launcher name EasyTally, Host hannusoft.com, Start URL /login?source=app, theme #064e3b, background #ffffff. For the very first build keep 'Signing key: New' and download the zip. **Keep the downloaded zip (signing.keystore, signing-key-info.txt with the alias and passwords) safe for ever, with a backup copy: every future update must be signed with this same key.**

## 3. Create the app in Play Console
Create app > name EASYTALLY BOOKS, default language English (India), App, Free. Under Release > Testing > Closed testing (or Internal testing), create a release and upload the .aab file from the zip. Accept Play App Signing.

## 4. Wrong signing key? (every update uses the SAME key)
**Every future AAB must be signed with the SAME upload key.** In PWABuilder choose Signing key > **"Use mine"** and upload the saved signing.keystore with the same key alias, key password and store password from signing-key-info.txt. If Play Console says the AAB is signed with the wrong key, rebuild it this way. **If the key is lost:** in Play Console open Test and release > App integrity > App signing > **"Request upload key reset"**, make a new key in PWABuilder (Signing key: New), then create the certificate with: keytool -export -rfc -keystore signing.keystore -alias <alias> -file upload_certificate.pem and upload upload_certificate.pem in that request. Google usually approves it in 1 to 2 days; after that use the new key with "Use mine" every time.

## 5. Copy the SHA-256 fingerprint here
In Play Console open Test and release > App integrity > App signing. Copy the 'SHA-256 certificate fingerprint' of the App signing key certificate (and the Upload key one too) and paste them into 'Signing fingerprints' on this page. Save, then Redeploy so https://hannusoft.com/.well-known/assetlinks.json carries them. Without this the app shows a browser address bar.

## 6. Fill in the store listing
Main store listing: use the app name, short and full description below (add the Hindi translation under Translations), upload the 512 icon, the 1024 x 500 feature graphic and the phone screenshots from this page. Category: Business. Contact email support@hannusoft.com, website https://hannusoft.com.

## 7. App content
Privacy policy URL: https://hannusoft.com/privacy. Account deletion URL: https://hannusoft.com/delete-account. Ads: No. Content rating: fill the questionnaire (business app, no violence, no user-to-user chat) to get 'Everyone'. Target audience: 18+. Data safety: collects name, email, phone, business and financial records for app functionality and account management; encrypted in transit; users can request deletion; not shared or sold.

## 8. App access for reviewers
Choose 'All or some functionality is restricted' and give a demo login (for example a demo business account email and password made for Google reviewers) with the note: open the app, sign in, the dashboard shows sample data.

## 9. Closed testing, then production
Add testers' emails to the closed test, share the opt-in link and let them install from Play. When it works (and for a personal account after 12 testers for 14 days), go to Production > Create release, promote the same build and send for review. Review usually takes 1 to 7 days.

## 10. Updates
Every Redeploy of hannusoft.com updates the Play app automatically. You only upload a new AAB if the app name, icon, package or Android settings change (use the same signing key and raise the version code).

## Files in the app
- Digital Asset Links: https://hannusoft.com/.well-known/assetlinks.json (fingerprints edited in Super Admin > Play Store, then Redeploy).
- Privacy policy: https://hannusoft.com/privacy · Terms: https://hannusoft.com/terms · Account deletion: https://hannusoft.com/delete-account
- Graphics: /play/icon-512.png, /play/feature-graphic-1024x500.png, /play/screenshots/*.jpg (1080x1920).
