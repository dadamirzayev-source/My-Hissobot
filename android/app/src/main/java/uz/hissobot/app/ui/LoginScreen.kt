package uz.hissobot.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import uz.hissobot.app.ApiException

@Composable
fun LoginScreen() {
    val app = LocalApp.current
    val scope = rememberCoroutineScope()
    var server by remember { mutableStateOf(app.prefs.serverUrl) }
    var password by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var waitingId by remember { mutableStateOf<String?>(null) }

    fun done(token: String) {
        app.prefs.token = token
        app.loggedIn = true
    }

    fun submit() {
        var url = server.trim().trimEnd('/')
        if (!url.startsWith("http")) url = "http://$url"
        server = url
        app.prefs.serverUrl = url
        app.prefs.token = null
        error = null
        busy = true
        scope.launch {
            try {
                val r = app.api.login(password)
                if (r.optString("status") == "approved") done(r.getString("token"))
                else waitingId = r.getString("request_id")
            } catch (e: CancellationException) {
                throw e
            } catch (e: ApiException) {
                error = if (e.code == 404) "Сервер не обновлён. Сначала обновите сервер." else e.message
            } catch (e: Exception) {
                error = "Ошибка: ${e.message}"
            } finally {
                busy = false
            }
        }
    }

    // ждём, пока владелец нажмёт «Разрешить» в Telegram
    LaunchedEffect(waitingId) {
        val id = waitingId ?: return@LaunchedEffect
        repeat(100) {
            delay(2000)
            try {
                val r = app.api.loginStatus(id)
                when (r.optString("status")) {
                    "approved" -> {
                        done(r.getString("token")); return@LaunchedEffect
                    }
                    "denied" -> {
                        error = "Вход запрещён в Telegram"; waitingId = null; return@LaunchedEffect
                    }
                    "expired" -> {
                        error = "Время ожидания вышло. Попробуйте ещё раз."; waitingId = null; return@LaunchedEffect
                    }
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                // нет связи: пробуем снова
            }
        }
        waitingId = null
        error = "Время ожидания вышло. Попробуйте ещё раз."
    }

    Surface(color = Navy, contentColor = Color.White, modifier = Modifier.fillMaxSize()) {
        Column(
            Modifier.fillMaxSize().systemBarsPadding().imePadding().verticalScroll(rememberScrollState()).padding(24.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Spacer(Modifier.height(48.dp))
            Box(Modifier.size(76.dp).background(Emerald, RoundedCornerShape(22.dp)), contentAlignment = Alignment.Center) {
                Text("H", fontSize = 40.sp, fontWeight = FontWeight.Black, color = Color.White)
            }
            Spacer(Modifier.height(18.dp))
            Text("MY HISSOBOT", fontSize = 28.sp, fontWeight = FontWeight.Bold)
            Text("Учёт товара и долгов", color = Color.White.copy(alpha = 0.65f))
            Spacer(Modifier.height(36.dp))

            Surface(shape = RoundedCornerShape(24.dp), color = Color.White, contentColor = MaterialTheme.colorScheme.onSurface) {
                Column(Modifier.fillMaxWidth().padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    if (waitingId != null) {
                        Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.fillMaxWidth()) {
                            CircularProgressIndicator(color = Emerald)
                            Spacer(Modifier.height(16.dp))
                            Text("Откройте Telegram", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                            Spacer(Modifier.height(6.dp))
                            Text(
                                "Бот прислал вам запрос на вход. Нажмите «✅ Разрешить».",
                                textAlign = TextAlign.Center, color = Muted,
                            )
                            Spacer(Modifier.height(12.dp))
                            TextButton(onClick = { waitingId = null }) { Text("Отмена") }
                        }
                    } else {
                        Text("Вход", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                        OutlinedTextField(
                            value = server, onValueChange = { server = it }, singleLine = true,
                            label = { Text("Адрес сервера") },
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                            modifier = Modifier.fillMaxWidth(),
                        )
                        OutlinedTextField(
                            value = password, onValueChange = { password = it }, singleLine = true,
                            label = { Text("Пароль") },
                            visualTransformation = PasswordVisualTransformation(),
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                            modifier = Modifier.fillMaxWidth(),
                        )
                        error?.let { Text(it, color = DebtRed) }
                        Button(
                            onClick = { submit() },
                            enabled = !busy && password.isNotEmpty() && server.isNotBlank(),
                            colors = ButtonDefaults.buttonColors(containerColor = Navy),
                            modifier = Modifier.fillMaxWidth().height(52.dp),
                        ) {
                            if (busy) CircularProgressIndicator(Modifier.size(20.dp), color = Color.White, strokeWidth = 2.dp)
                            else Text("Войти", fontSize = 16.sp)
                        }
                        Text(
                            "После пароля подтвердите вход в Telegram-боте.",
                            color = Muted, style = MaterialTheme.typography.bodySmall,
                        )
                    }
                }
            }
        }
    }
}
