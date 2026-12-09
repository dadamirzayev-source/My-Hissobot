package uz.hissobot.app

import android.app.KeyguardManager
import android.os.Bundle
import android.os.SystemClock
import android.widget.Toast
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.biometric.BiometricManager.Authenticators.BIOMETRIC_WEAK
import androidx.biometric.BiometricManager.Authenticators.DEVICE_CREDENTIAL
import androidx.biometric.BiometricPrompt
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.lifecycleScope
import uz.hissobot.app.ui.AppRoot
import uz.hissobot.app.ui.AppState
import uz.hissobot.app.ui.HissobotTheme
import uz.hissobot.app.ui.LockScreen

/** MY HISSOBOT: учёт товара и долгов. Вход в приложение: отпечаток пальца или PIN телефона. */
class MainActivity : FragmentActivity() {
    private var unlocked by mutableStateOf(false)
    private var authInProgress = false
    private var backgroundSince = 0L

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        unlocked = savedInstanceState?.getBoolean("unlocked") ?: false
        val prefs = Prefs(this)
        val state = AppState(prefs, Api(prefs), lifecycleScope)
        setContent {
            HissobotTheme {
                if (unlocked) AppRoot(state) else LockScreen(onUnlock = { lock() })
            }
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putBoolean("unlocked", unlocked)
    }

    override fun onStart() {
        super.onStart()
        if (unlocked && backgroundSince > 0 && SystemClock.elapsedRealtime() - backgroundSince > RELOCK_AFTER_MS) {
            unlocked = false
        }
        backgroundSince = 0
        if (!unlocked) lock()
    }

    override fun onStop() {
        super.onStop()
        if (!authInProgress && !isChangingConfigurations) backgroundSince = SystemClock.elapsedRealtime()
    }

    private fun lock() {
        if (authInProgress) return
        val km = getSystemService(KEYGUARD_SERVICE) as KeyguardManager?
        if (km == null || !km.isDeviceSecure) {
            Toast.makeText(this, "Включите на телефоне PIN-код или отпечаток для защиты", Toast.LENGTH_LONG).show()
            unlocked = true
            return
        }
        authInProgress = true
        val prompt = BiometricPrompt(this, ContextCompat.getMainExecutor(this),
            object : BiometricPrompt.AuthenticationCallback() {
                override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                    authInProgress = false
                    unlocked = true
                }

                override fun onAuthenticationError(errorCode: Int, errString: CharSequence) {
                    authInProgress = false
                }
            })
        val info = BiometricPrompt.PromptInfo.Builder()
            .setTitle("MY HISSOBOT")
            .setSubtitle("Отпечаток пальца или PIN-код")
            .setAllowedAuthenticators(BIOMETRIC_WEAK or DEVICE_CREDENTIAL)
            .build()
        prompt.authenticate(info)
    }

    companion object {
        private const val RELOCK_AFTER_MS = 60_000L
    }
}
