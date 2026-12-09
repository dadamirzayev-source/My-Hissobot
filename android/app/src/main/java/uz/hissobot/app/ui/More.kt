package uz.hissobot.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ExitToApp
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import uz.hissobot.app.BuildConfig
import uz.hissobot.app.money
import uz.hissobot.app.periodRange
import uz.hissobot.app.prettyDate
import uz.hissobot.app.qty
import uz.hissobot.app.today

// ================= прибыль =================

@Composable
fun ProfitTab() {
    var period by rememberSaveable { mutableStateOf("0") }
    val (from, to) = periodRange(period.toInt())
    val loader = rememberLoader("profit$period") { profit(from, to) }
    TabScaffold(topBar = { Bar("Прибыль", subtitle = "По выданному товару, в долларах") }) { pad ->
        Column(Modifier.padding(pad)) {
            Column(Modifier.padding(horizontal = 16.dp, vertical = 4.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Choice(listOf("0" to "Всё время", "1" to "Этот месяц"), period, { period = it })
                Choice(listOf("2" to "Прошлый месяц", "3" to "Этот год"), period, { period = it })
            }
            LoadBox(loader) { p ->
                LazyColumn(contentPadding = ListPadding, verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    item {
                        HeroCard {
                            Text("Прибыль", color = Color.White.copy(alpha = 0.7f))
                            Text(
                                money(p.profit, "USD"), fontSize = 32.sp, fontWeight = FontWeight.Bold,
                                color = if (p.profit.signum() >= 0) Color(0xFF6EE7B7) else Color(0xFFFCA5A5),
                            )
                            Spacer(Modifier.height(8.dp))
                            Row {
                                Column(Modifier.weight(1f)) {
                                    Text("Продажи", color = Color.White.copy(alpha = 0.6f), fontSize = 12.sp)
                                    Text(money(p.revenue, "USD"), fontWeight = FontWeight.SemiBold)
                                }
                                Column(Modifier.weight(1f)) {
                                    Text("Себестоимость", color = Color.White.copy(alpha = 0.6f), fontSize = 12.sp)
                                    Text(money(p.cost, "USD"), fontWeight = FontWeight.SemiBold)
                                }
                            }
                        }
                    }
                    if (p.rows.isEmpty()) item { EmptyText("За этот период товар не выдавался.") }
                    else item { SectionTitle("По товарам") }
                    items(p.rows) { r ->
                        AppCard {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f)) {
                                    Text(r.productName, fontWeight = FontWeight.Bold)
                                    Text("Продано: ${qty(r.qty)} ${r.unit}", color = Muted, style = MaterialTheme.typography.bodySmall)
                                }
                                Text(
                                    money(r.profit, "USD"), fontWeight = FontWeight.Bold,
                                    color = if (r.profit.signum() >= 0) Emerald else DebtRed,
                                )
                            }
                            KeyValue("Продажи", money(r.revenue, "USD"))
                            KeyValue("Себестоимость", money(r.cost, "USD"))
                            if (r.noCost) Text("⚠ Товара нет ни в одной партии: себестоимость неизвестна", color = Amber, style = MaterialTheme.typography.bodySmall)
                            if (r.noRate > 0) Text("⚠ Операций без курса: ${r.noRate}", color = Amber, style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
            }
        }
    }
}

// ================= ещё =================

@Composable
fun MoreTab() {
    val app = LocalApp.current
    val rates = rememberLoader("rates") { rates() }
    var askLogout by remember { mutableStateOf(false) }
    TabScaffold(topBar = { Bar("Ещё") }) { pad ->
        LazyColumn(Modifier.padding(pad), contentPadding = ListPadding, verticalArrangement = Arrangement.spacedBy(8.dp)) {
            item {
                AppCard(onClick = { app.open(Screen.Rates) }) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text("Курс ЦБ Узбекистана", fontWeight = FontWeight.Bold)
                            Text(
                                rates.data?.today?.let { "1 $ = ${money(it, "UZS")}" } ?: "Загрузка…",
                                color = Muted,
                            )
                        }
                        Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, tint = Muted)
                    }
                }
            }
            item {
                AppCard {
                    Text("Сервер", fontWeight = FontWeight.Bold)
                    Text(app.prefs.serverUrl, color = Muted)
                    Spacer(Modifier.height(4.dp))
                    Text(
                        "Вход защищён отпечатком пальца или PIN-кодом телефона. Новый вход подтверждается в Telegram-боте.",
                        color = Muted, style = MaterialTheme.typography.bodySmall,
                    )
                }
            }
            item {
                OutlinedButton(onClick = { askLogout = true }, modifier = Modifier.fillMaxWidth()) {
                    Icon(Icons.AutoMirrored.Filled.ExitToApp, null, tint = DebtRed)
                    Spacer(Modifier.width(8.dp))
                    Text("Выйти", color = DebtRed)
                }
            }
            item {
                Text(
                    "MY HISSOBOT ${BuildConfig.VERSION_NAME}",
                    color = Muted, style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.fillMaxWidth().padding(top = 16.dp),
                    textAlign = androidx.compose.ui.text.style.TextAlign.Center,
                )
            }
        }
    }
    if (askLogout) {
        ConfirmDialog("Выйти?", "Для входа снова понадобятся пароль и подтверждение в Telegram.", "Выйти",
            onDismiss = { askLogout = false }) { app.logout() }
    }
}

// ================= курс =================

@Composable
fun RatesScreen() {
    val app = LocalApp.current
    val loader = rememberLoader("rates") { rates() }
    var setting by remember { mutableStateOf(false) }
    val busy = remember { mutableStateOf(false) }
    Scaffold(topBar = { Bar("Курс доллара", back = true, subtitle = "Центральный банк Узбекистана") }) { pad ->
        LoadBox(loader, Modifier.padding(pad)) { r ->
            LazyColumn(contentPadding = ListPadding, verticalArrangement = Arrangement.spacedBy(8.dp)) {
                item {
                    HeroCard {
                        Text("Сегодня", color = Color.White.copy(alpha = 0.7f))
                        Text(r.today?.let { "1 $ = ${money(it, "UZS")}" } ?: "Курса нет", fontSize = 26.sp, fontWeight = FontWeight.Bold)
                        Spacer(Modifier.height(4.dp))
                        Text("Обновляется автоматически каждые 3 часа", color = Color.White.copy(alpha = 0.6f), fontSize = 13.sp)
                    }
                }
                item {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(
                            onClick = { app.run(busy, done = "Курс ЦБ обновлён") { refreshRate() } },
                            enabled = !busy.value,
                            colors = ButtonDefaults.buttonColors(containerColor = Emerald),
                            modifier = Modifier.weight(1f),
                        ) {
                            Icon(Icons.Default.Refresh, null); Spacer(Modifier.width(6.dp)); Text("Обновить")
                        }
                        OutlinedButton(onClick = { setting = true }, modifier = Modifier.weight(1f)) { Text("Задать вручную") }
                    }
                }
                item { SectionTitle("История") }
                item {
                    AppCard {
                        r.rows.forEachIndexed { i, row ->
                            if (i > 0) HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                            Row(Modifier.fillMaxWidth().padding(vertical = 10.dp)) {
                                Text(prettyDate(row.date), modifier = Modifier.weight(1f))
                                if (row.source == "manual") Text("вручную  ", color = Amber, style = MaterialTheme.typography.bodySmall)
                                Text(money(row.value, "UZS"), fontWeight = FontWeight.Medium)
                            }
                        }
                        if (r.rows.isEmpty()) Text("Пока пусто", color = Muted)
                    }
                }
            }
        }
    }
    if (setting) {
        var date by remember { mutableStateOf(today()) }
        var value by remember { mutableStateOf("") }
        val b = remember { mutableStateOf(false) }
        FormDialog("Курс вручную", { setting = false }, {
            app.run(b, done = "Курс сохранён", ok = { setting = false }) { setRate(date, value) }
        }, busy = b.value, enabled = value.isNotBlank()) {
            DateField("Дата", date, { date = it })
            NumField(value, { value = it }, "1 $ =", suffix = "сум")
            Text("Ручной курс не заменяется автоматическим.", color = Muted, style = MaterialTheme.typography.bodySmall)
        }
    }
}
