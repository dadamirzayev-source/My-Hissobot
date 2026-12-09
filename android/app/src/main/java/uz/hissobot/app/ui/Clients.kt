@file:OptIn(ExperimentalMaterial3Api::class)

package uz.hissobot.app.ui

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Call
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject
import uz.hissobot.app.Balance
import uz.hissobot.app.ClientRow
import uz.hissobot.app.Op
import uz.hissobot.app.Product
import uz.hissobot.app.money
import uz.hissobot.app.parseNum
import uz.hissobot.app.prettyDate
import uz.hissobot.app.qty
import uz.hissobot.app.today
import java.math.BigDecimal
import java.math.RoundingMode

// ================= список клиентов =================

@Composable
fun ClientsTab() {
    val app = LocalApp.current
    val loader = rememberLoader("dashboard") { dashboard() }
    var adding by remember { mutableStateOf(false) }
    var query by rememberSaveable { mutableStateOf("") }
    val rate = loader.data?.rate

    TabScaffold(
        topBar = { Bar("Клиенты", subtitle = rate?.let { "Курс ЦБ: 1 $ = ${money(it, "UZS")}" }) },
        fab = {
            ExtendedFloatingActionButton(
                onClick = { adding = true },
                icon = { Icon(Icons.Default.Add, null) },
                text = { Text("Клиент") },
                containerColor = Navy, contentColor = Color.White,
            )
        },
    ) { pad ->
        LoadBox(loader, Modifier.padding(pad)) { d ->
            val shown = d.clients.filter {
                query.isBlank() || it.info.name.contains(query.trim(), true) || (it.info.phone ?: "").contains(query.trim())
            }
            LazyColumn(contentPadding = ListPadding, verticalArrangement = Arrangement.spacedBy(8.dp)) {
                item { TotalsCard(d.total) }
                if (d.attention.isNotEmpty()) {
                    item { SectionTitle("Ждут ответа клиента") }
                    items(d.attention, key = { "a${it.id}" }) { op ->
                        OpCard(op, showClient = true) { app.open(Screen.Client(op.clientId)) }
                    }
                }
                item {
                  Column {
                    SectionTitle("Клиенты (${d.clients.size})")
                    if (d.clients.size > 5) {
                        OutlinedTextField(
                            value = query, onValueChange = { query = it }, singleLine = true,
                            placeholder = { Text("Поиск по имени или телефону") },
                            leadingIcon = { Icon(Icons.Default.Search, null) },
                            shape = RoundedCornerShape(14.dp),
                            modifier = Modifier.fillMaxWidth().padding(bottom = 4.dp),
                        )
                    }
                  }
                }
                items(shown, key = { it.info.id }) { row -> ClientRowCard(row) { app.open(Screen.Client(row.info.id)) } }
                if (d.clients.isEmpty()) item { EmptyText("Клиентов пока нет. Нажмите «Клиент», чтобы добавить.") }
            }
        }
    }
    if (adding) ClientDialog(null) { adding = false }
}

@Composable
private fun TotalsCard(total: Balance) {
    HeroCard {
        Text("Вам должны", color = Color.White.copy(alpha = 0.7f))
        Spacer(Modifier.height(6.dp))
        Text(money(total.usd, "USD"), fontSize = 30.sp, fontWeight = FontWeight.Bold)
        Text(money(total.uzs, "UZS"), fontSize = 22.sp, fontWeight = FontWeight.SemiBold)
        total.totalUsd?.let {
            Spacer(Modifier.height(8.dp))
            Text("Всего ≈ ${money(it, "USD")} по курсу ЦБ", color = Color.White.copy(alpha = 0.6f), fontSize = 13.sp)
        }
    }
}

@Composable
private fun ClientRowCard(row: ClientRow, onClick: () -> Unit) {
    AppCard(onClick = onClick) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Avatar(row.info.name)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(row.info.name, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                val sub = listOfNotNull(row.info.phone, if (row.info.botConnected) "бот ✓" else null).joinToString(" · ")
                if (sub.isNotEmpty()) Text(sub, color = Muted, style = MaterialTheme.typography.bodySmall)
            }
            DebtLines(row.balance)
        }
    }
}

@Composable
fun DebtLines(b: Balance) {
    Column(horizontalAlignment = Alignment.End) {
        if (b.usd.signum() == 0 && b.uzs.signum() == 0) {
            Text("нет долга", color = Muted, style = MaterialTheme.typography.bodySmall)
        }
        if (b.usd.signum() != 0) Text(money(b.usd, "USD"), color = debtColor(b.usd), fontWeight = FontWeight.Bold)
        if (b.uzs.signum() != 0) Text(money(b.uzs, "UZS"), color = debtColor(b.uzs), fontWeight = FontWeight.Bold)
    }
}

/** Добавить (client == null) или изменить клиента. */
@Composable
private fun ClientDialog(client: uz.hissobot.app.ClientInfo?, onClose: () -> Unit) {
    val app = LocalApp.current
    var name by remember { mutableStateOf(client?.name ?: "") }
    var phone by remember { mutableStateOf(client?.phone ?: "") }
    var note by remember { mutableStateOf(client?.note ?: "") }
    val busy = remember { mutableStateOf(false) }
    FormDialog(
        title = if (client == null) "Новый клиент" else "Данные клиента",
        onDismiss = onClose,
        busy = busy.value,
        enabled = name.isNotBlank(),
        onConfirm = {
            if (client == null) {
                var id = 0
                app.run(busy, ok = { onClose(); app.open(Screen.Client(id)) }) { id = createClient(name, phone, note) }
            } else {
                app.run(busy, done = "Сохранено", ok = onClose) { editClient(client.id, name, phone, note) }
            }
        },
    ) {
        TextField(name, { name = it }, "Имя")
        TextField(phone, { phone = it }, "Телефон", keyboard = KeyboardType.Phone)
        TextField(note, { note = it }, "Заметка", singleLine = false)
    }
}

// ================= карточка клиента =================

@Composable
fun ClientScreen(id: Int) {
    val app = LocalApp.current
    val context = LocalContext.current
    val loader = rememberLoader("client$id") { client(id) }
    var editing by remember { mutableStateOf(false) }
    var selected by remember { mutableStateOf<Op?>(null) }
    val d = loader.data

    fun share() {
        val link = d?.inviteLink ?: "/start ${d?.inviteCode}"
        val text = "Здравствуйте! Здесь вы можете видеть свой долг и подтверждать получение товара: $link"
        context.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text), "Отправить ссылку"))
    }

    Scaffold(
        topBar = {
            Bar(d?.client?.name ?: "Клиент", back = true) {
                d?.client?.phone?.let { ph ->
                    IconButton(onClick = { context.startActivity(Intent(Intent.ACTION_DIAL, Uri.parse("tel:$ph"))) }) {
                        Icon(Icons.Default.Call, "Позвонить")
                    }
                }
                if (d != null) IconButton(onClick = { editing = true }) { Icon(Icons.Default.Edit, "Изменить") }
            }
        },
    ) { pad ->
        LoadBox(loader, Modifier.padding(pad)) { c ->
            LazyColumn(contentPadding = ListPadding, verticalArrangement = Arrangement.spacedBy(8.dp)) {
                item {
                    HeroCard {
                        Text("Долг клиента", color = Color.White.copy(alpha = 0.7f))
                        Spacer(Modifier.height(6.dp))
                        Row {
                            Column(Modifier.weight(1f)) {
                                Text("Доллары", color = Color.White.copy(alpha = 0.6f), fontSize = 12.sp)
                                Text(money(c.balance.usd, "USD"), fontSize = 24.sp, fontWeight = FontWeight.Bold)
                            }
                            Column(Modifier.weight(1f)) {
                                Text("Сумы", color = Color.White.copy(alpha = 0.6f), fontSize = 12.sp)
                                Text(money(c.balance.uzs, "UZS"), fontSize = 24.sp, fontWeight = FontWeight.Bold)
                            }
                        }
                        c.balance.totalUsd?.let {
                            Spacer(Modifier.height(8.dp))
                            Text("Всего ≈ ${money(it, "USD")} по курсу ЦБ", color = Color.White.copy(alpha = 0.6f), fontSize = 13.sp)
                        }
                    }
                }
                item {
                    val name = c.client.name
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 4.dp)) {
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            BigAction("Дал товар", "+ долг", Navy, Modifier.weight(1f)) {
                                app.open(Screen.AddOp(id, name, "give_goods"))
                            }
                            BigAction("Получил деньги", "− долг", Emerald, Modifier.weight(1f)) {
                                app.open(Screen.AddOp(id, name, "receive_money"))
                            }
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedButton(onClick = { app.open(Screen.AddOp(id, name, "receive_goods")) }, modifier = Modifier.weight(1f)) {
                                Text("Получил товар")
                            }
                            OutlinedButton(onClick = { app.open(Screen.AddOp(id, name, "adjust")) }, modifier = Modifier.weight(1f)) {
                                Text("Корректировка")
                            }
                        }
                    }
                }
                if (!c.client.botConnected) {
                    item {
                        AppCard {
                            Text("Бот не подключён", fontWeight = FontWeight.SemiBold)
                            Text(
                                "Отправьте клиенту ссылку. Он увидит свой долг и будет подтверждать товар.",
                                color = Muted, style = MaterialTheme.typography.bodySmall,
                            )
                            Spacer(Modifier.height(8.dp))
                            Button(onClick = { share() }, colors = ButtonDefaults.buttonColors(containerColor = Emerald)) {
                                Icon(Icons.Default.Share, null, Modifier.size(18.dp))
                                Spacer(Modifier.width(8.dp))
                                Text("Отправить ссылку")
                            }
                        }
                    }
                }
                c.client.note?.let { note -> item { AppCard { Text(note, color = Muted) } } }
                item { SectionTitle("История (${c.history.size})") }
                items(c.history, key = { it.id }) { op -> OpCard(op) { selected = op } }
                if (c.history.isEmpty()) item { EmptyText("Операций пока нет") }
            }
        }
    }
    if (editing && d != null) ClientDialog(d.client) { editing = false }
    selected?.let { op -> OpDialog(op) { selected = null } }
}

@Composable
private fun BigAction(title: String, sub: String, color: Color, modifier: Modifier, onClick: () -> Unit) {
    Button(
        onClick = onClick,
        colors = ButtonDefaults.buttonColors(containerColor = color),
        shape = RoundedCornerShape(16.dp),
        modifier = modifier.height(64.dp),
    ) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(title, fontWeight = FontWeight.Bold)
            Text(sub, fontSize = 12.sp, color = Color.White.copy(alpha = 0.75f))
        }
    }
}

@Composable
fun OpCard(op: Op, showClient: Boolean = false, onClick: () -> Unit) {
    val cancelled = op.status == "cancelled"
    val plus = op.signedAmount.signum() > 0
    AppCard(onClick = onClick) {
        Row(verticalAlignment = Alignment.Top) {
            Box(
                Modifier.size(38.dp).background(if (plus) Color(0xFFFDE8E8) else Color(0xFFD5F5E8), CircleShape),
                contentAlignment = Alignment.Center,
            ) {
                Text(if (plus) "+" else "−", fontWeight = FontWeight.Bold, fontSize = 20.sp, color = if (plus) DebtRed else Emerald)
            }
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                if (showClient && op.clientName != null) Text(op.clientName, fontWeight = FontWeight.Bold)
                Text(
                    op.typeLabel + (op.productName?.let { ": $it" } ?: ""),
                    fontWeight = if (showClient) FontWeight.Normal else FontWeight.SemiBold,
                    textDecoration = if (cancelled) TextDecoration.LineThrough else null,
                )
                if (op.qty != null && op.price != null) {
                    Text("${qty(op.qty)} × ${money(op.price, op.currency)}", color = Muted, style = MaterialTheme.typography.bodySmall)
                }
                Text(prettyDate(op.date), color = Muted, style = MaterialTheme.typography.bodySmall)
                op.note?.let { Text(it, color = Muted, style = MaterialTheme.typography.bodySmall) }
                op.clientComment?.let { Text("Клиент: $it", color = DebtRed, style = MaterialTheme.typography.bodySmall) }
            }
            Column(horizontalAlignment = Alignment.End) {
                Text(
                    (if (plus) "+" else "") + money(op.signedAmount, op.currency),
                    fontWeight = FontWeight.Bold,
                    color = if (cancelled) Muted else if (plus) DebtRed else Emerald,
                    textDecoration = if (cancelled) TextDecoration.LineThrough else null,
                )
                if (op.status != "confirmed") {
                    Spacer(Modifier.height(4.dp))
                    StatusChip(op.status, op.statusLabel)
                }
            }
        }
    }
}

@Composable
private fun OpDialog(op: Op, onClose: () -> Unit) {
    val app = LocalApp.current
    var askCancel by remember { mutableStateOf(false) }
    AlertDialog(
        onDismissRequest = onClose,
        containerColor = Color.White,
        title = { Text(op.typeLabel) },
        text = {
            Column {
                op.productName?.let { KeyValue("Товар", it) }
                if (op.qty != null) KeyValue("Количество", qty(op.qty))
                if (op.price != null) KeyValue("Цена за 1", money(op.price, op.currency))
                KeyValue("Сумма", money(op.amount, op.currency), bold = true)
                KeyValue("Дата", prettyDate(op.date))
                op.rate?.let { KeyValue("Курс ЦБ", money(it, "UZS")) }
                KeyValue("Статус", op.statusLabel)
                op.note?.let { KeyValue("Заметка", it) }
                op.clientComment?.let { KeyValue("Клиент пишет", it, DebtRed) }
                if (op.status != "cancelled") {
                    Spacer(Modifier.height(16.dp))
                    if (op.status == "pending" || op.status == "disputed") {
                        Button(
                            onClick = { app.run(done = "Отмечено как подтверждённое", ok = onClose) { confirmOp(op.id) } },
                            colors = ButtonDefaults.buttonColors(containerColor = Emerald),
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Icon(Icons.Default.Check, null); Spacer(Modifier.width(8.dp)); Text("Отметить подтверждённой")
                        }
                    }
                    OutlinedButton(onClick = { askCancel = true }, modifier = Modifier.fillMaxWidth()) {
                        Icon(Icons.Default.Close, null, tint = DebtRed); Spacer(Modifier.width(8.dp))
                        Text("Отменить операцию", color = DebtRed)
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = onClose) { Text("Закрыть") } },
    )
    if (askCancel) {
        ConfirmDialog(
            "Отменить операцию?", "Она не будет входить в долг клиента.", "Отменить",
            onDismiss = { askCancel = false },
        ) { app.run(done = "Операция отменена", ok = onClose) { cancelOp(op.id) } }
    }
}

// ================= новая операция =================

@Composable
fun AddOpScreen(s: Screen.AddOp) {
    val app = LocalApp.current
    val catalog = rememberLoader("catalog") { catalog() }
    var type by rememberSaveable { mutableStateOf(s.type) }
    var date by rememberSaveable { mutableStateOf(today()) }
    var currency by rememberSaveable { mutableStateOf(app.prefs.lastCurrency) }
    var productId by rememberSaveable { mutableStateOf<Int?>(null) }
    var qtyText by rememberSaveable { mutableStateOf("") }
    var price by rememberSaveable { mutableStateOf("") }
    var amount by rememberSaveable { mutableStateOf("") }
    var increase by rememberSaveable { mutableStateOf(true) }
    var note by rememberSaveable { mutableStateOf("") }
    val busy = remember { mutableStateOf(false) }

    val goods = type == "give_goods" || type == "receive_goods"
    val products = catalog.data?.products ?: emptyList()
    val product: Product? = products.firstOrNull { it.id == productId }
    val cur = if (currency == "USD") "$" else "сум"
    val q = parseNum(qtyText)
    val p = parseNum(price)
    val a = parseNum(amount)
    val total: BigDecimal? = if (goods) (if (q != null && p != null) q.multiply(p).setScale(2, RoundingMode.HALF_UP) else null) else a
    val valid = total != null && total.signum() > 0 && (type != "give_goods" || product != null)

    fun save() {
        val body = JSONObject().put("type", type).put("currency", currency).put("date", date).put("note", note)
        if (goods) {
            body.put("qty", qtyText).put("price", price)
            productId?.let { body.put("product_id", it) }
        } else {
            body.put("amount", if (type == "adjust" && !increase) "-$amount" else amount)
        }
        app.prefs.lastCurrency = currency
        app.run(busy, done = "Сохранено", ok = { app.back() }) { addOperation(s.clientId, body) }
    }

    Scaffold(topBar = { Bar("Новая операция", back = true, subtitle = s.clientName) }) { pad ->
        Column(
            Modifier.padding(pad).fillMaxSize().imePadding().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text("Что произошло?", fontWeight = FontWeight.SemiBold)
            Choice(listOf("give_goods" to "Дал товар", "receive_money" to "Получил деньги"), type, { type = it })
            Choice(listOf("receive_goods" to "Получил товар", "adjust" to "Корректировка"), type, { type = it })
            Text("Валюта", fontWeight = FontWeight.SemiBold)
            Choice(listOf("USD" to "Доллар $", "UZS" to "Сум"), currency, { currency = it })

            if (goods) {
                if (catalog.data != null && products.isEmpty()) {
                    AppCard {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Icon(Icons.Default.Warning, null, tint = Amber)
                            Spacer(Modifier.width(8.dp))
                            Text("Товаров пока нет. Добавьте их во вкладке «Товары».")
                        }
                    }
                } else {
                    ProductPicker(products, product, { productId = it.id })
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    NumField(qtyText, { qtyText = it }, "Количество", Modifier.weight(1f), suffix = product?.unit ?: "шт")
                    NumField(price, { price = it }, "Цена за 1", Modifier.weight(1f), suffix = cur)
                }
            } else if (type == "adjust") {
                Choice(listOf("up" to "Увеличить долг", "down" to "Уменьшить долг"), if (increase) "up" else "down", { increase = it == "up" })
                NumField(amount, { amount = it }, "Сумма", suffix = cur)
            } else {
                NumField(amount, { amount = it }, "Сумма", suffix = cur)
            }
            DateField("Дата", date, { date = it })
            TextField(note, { note = it }, "Заметка (необязательно)", singleLine = false)

            AppCard {
                val sign = when {
                    type == "give_goods" -> "+"
                    type == "adjust" -> if (increase) "+" else "−"
                    else -> "−"
                }
                Text("Долг клиента изменится на", color = Muted, style = MaterialTheme.typography.bodySmall)
                Text(
                    if (total != null) sign + " " + money(total, currency) else "—",
                    fontSize = 24.sp, fontWeight = FontWeight.Bold,
                    color = if (sign == "+") DebtRed else Emerald,
                )
                if (type == "give_goods") {
                    Text(
                        "Если клиент подключён к боту, он получит сообщение и подтвердит товар.",
                        color = Muted, style = MaterialTheme.typography.bodySmall,
                    )
                }
            }
            Button(
                onClick = { save() },
                enabled = valid && !busy.value,
                colors = ButtonDefaults.buttonColors(containerColor = Navy),
                shape = RoundedCornerShape(16.dp),
                modifier = Modifier.fillMaxWidth().height(56.dp).navigationBarsPadding(),
            ) {
                if (busy.value) CircularProgressIndicator(Modifier.size(22.dp), color = Color.White, strokeWidth = 2.dp)
                else Text("Сохранить", fontSize = 17.sp)
            }
            Spacer(Modifier.height(24.dp))
        }
    }
}
