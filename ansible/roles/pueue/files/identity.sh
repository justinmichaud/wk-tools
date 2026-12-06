# wk's code-signing identity, made in the directory $1 (tasks/sign.yml, K22, 2026-12-06): a self-signed certificate
# whose extended key usage is code signing, and its key, in a keychain of wk's own there, as tried on tolken on
# 2026-12-05 (STATUS.md: codesign signed a copy of pueued with such an identity at once, untrusted as it was). cert.pem
# is written last, so a run cut short is made again whole.
set -eu
cd "$1"
rm -f key.pem new.pem id.p12 req.conf wk.keychain wk.keychain-db
# A config file, not -addext: macOS's /usr/bin/openssl is LibreSSL, and a config's extensions read the same in it and
# in OpenSSL 3 (which one is first on the setup's PATH is to be read live).
cat > req.conf <<CONF
[req]
distinguished_name = dn
x509_extensions = ext
prompt = no
[dn]
CN = wk pueued
[ext]
keyUsage = critical, digitalSignature
extendedKeyUsage = critical, codeSigning
CONF
openssl req -x509 -newkey rsa:2048 -nodes -days 7300 -config req.conf -keyout key.pem -out new.pem
# The PKCS#12's ciphers named: OpenSSL 3's defaults (AES, PBKDF2) are refused by `security import` ("MAC verification
# failed"), SHA-1 and 3DES are read by both it and LibreSSL. Its password is only for the file's way into the keychain.
openssl pkcs12 -export -inkey key.pem -in new.pem -out id.p12 -passout pass:wk -certpbe PBE-SHA1-3DES -keypbe PBE-SHA1-3DES -macalg sha1
# A keychain of its own, by its full path (a bare name is put under ~/Library/Keychains): no password, since what keeps
# the key is this directory's mode, the user's alone, which a password written beside it would not add to; no lock
# after a time or at sleep (set-keychain-settings with no option). Its key is given to codesign without a prompt
# (-T, and the partition list Apple's tools need since macOS 10.12: `security set-key-partition-list`).
security create-keychain -p "" "$1/wk.keychain"
security set-keychain-settings "$1/wk.keychain"
security unlock-keychain -p "" "$1/wk.keychain"
security import id.p12 -k "$1/wk.keychain" -P wk -T /usr/bin/codesign
security set-key-partition-list -S apple-tool:,apple: -s -k "" "$1/wk.keychain"
rm -f key.pem id.p12 req.conf
mv new.pem cert.pem
