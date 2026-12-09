package uz.hissobot.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.KeyguardManager;
import android.content.Intent;
import android.hardware.biometrics.BiometricManager;
import android.hardware.biometrics.BiometricPrompt;
import android.os.Build;
import android.os.CancellationSignal;
import android.os.SystemClock;
import android.view.View;
import android.widget.Toast;
import android.content.SharedPreferences;
import android.os.Bundle;
import android.text.InputType;
import android.webkit.CookieManager;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;

/** Приложение MY HISSOBOT: открывает программу учёта с вашего сервера. */
public class MainActivity extends Activity {
    private static final String PREFS = "hissobot";
    private static final String KEY_URL = "server_url";
    private static final long RELOCK_AFTER_MS = 60_000;
    private static final int REQ_CREDENTIAL = 42;
    private WebView web;
    private boolean unlocked = false;
    private boolean authInProgress = false;
    private long backgroundSince = 0;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        CookieManager.getInstance().setAcceptCookie(true);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
                if (req.isForMainFrame()) showOffline();
            }
        });
        setContentView(web);
        web.setVisibility(View.INVISIBLE);

        if (state != null) {
            web.restoreState(state);
        } else {
            String url = prefs().getString(KEY_URL, "");
            if (url.isEmpty()) askUrl(); else web.loadUrl(url);
        }
    }

    private SharedPreferences prefs() {
        return getSharedPreferences(PREFS, MODE_PRIVATE);
    }

    private void askUrl() {
        final EditText input = new EditText(this);
        input.setInputType(InputType.TYPE_TEXT_VARIATION_URI);
        input.setHint("https://hissobot.example.uz");
        input.setText(prefs().getString(KEY_URL, "https://"));
        new AlertDialog.Builder(this)
                .setTitle("Адрес сервера")
                .setView(input)
                .setCancelable(false)
                .setPositiveButton("OK", (d, w) -> {
                    String url = input.getText().toString().trim();
                    if (!url.startsWith("http")) url = "https://" + url;
                    prefs().edit().putString(KEY_URL, url).apply();
                    web.loadUrl(url);
                })
                .show();
    }

    private void showOffline() {
        new AlertDialog.Builder(this)
                .setTitle("Нет связи с сервером")
                .setMessage(prefs().getString(KEY_URL, ""))
                .setPositiveButton("Повторить", (d, w) -> web.reload())
                .setNegativeButton("Изменить адрес", (d, w) -> askUrl())
                .show();
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack(); else super.onBackPressed();
    }

    @Override
    protected void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();
    }

    // ---------- блокировка: отпечаток пальца или PIN телефона ----------

    @Override
    protected void onStart() {
        super.onStart();
        if (unlocked && backgroundSince > 0
                && SystemClock.elapsedRealtime() - backgroundSince > RELOCK_AFTER_MS) {
            unlocked = false;
        }
        if (!unlocked) lock();
    }

    @Override
    protected void onStop() {
        super.onStop();
        if (!authInProgress) backgroundSince = SystemClock.elapsedRealtime();
    }

    private void lock() {
        if (authInProgress) return;
        authInProgress = true;
        web.setVisibility(View.INVISIBLE);
        KeyguardManager km = (KeyguardManager) getSystemService(KEYGUARD_SERVICE);
        if (km == null || !km.isDeviceSecure()) {
            Toast.makeText(this, "Включите на телефоне PIN-код или отпечаток для защиты", Toast.LENGTH_LONG).show();
            onUnlocked();
            return;
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            BiometricPrompt.Builder b = new BiometricPrompt.Builder(this)
                    .setTitle("MY HISSOBOT")
                    .setSubtitle("Отпечаток пальца или PIN-код");
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                b.setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_WEAK
                        | BiometricManager.Authenticators.DEVICE_CREDENTIAL);
            } else {
                b.setDeviceCredentialAllowed(true);
            }
            b.build().authenticate(new CancellationSignal(), getMainExecutor(),
                    new BiometricPrompt.AuthenticationCallback() {
                        @Override
                        public void onAuthenticationSucceeded(BiometricPrompt.AuthenticationResult r) {
                            onUnlocked();
                        }

                        @Override
                        public void onAuthenticationError(int code, CharSequence msg) {
                            authInProgress = false;
                            finish();
                        }
                    });
        } else {
            Intent i = km.createConfirmDeviceCredentialIntent("MY HISSOBOT", "Введите PIN-код");
            if (i == null) onUnlocked(); else startActivityForResult(i, REQ_CREDENTIAL);
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_CREDENTIAL) {
            authInProgress = false;
            if (resultCode == RESULT_OK) onUnlocked(); else finish();
        }
    }

    private void onUnlocked() {
        authInProgress = false;
        unlocked = true;
        backgroundSince = 0;
        web.setVisibility(View.VISIBLE);
    }
}
