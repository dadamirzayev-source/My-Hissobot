package uz.hissobot.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject
import uz.hissobot.app.BatchDetail
import uz.hissobot.app.BatchItem
import uz.hissobot.app.Product
import uz.hissobot.app.money
import uz.hissobot.app.parseNum
import uz.hissobot.app.prettyDate
import uz.hissobot.app.qty
import uz.hissobot.app.today

@Composable
fun BatchesTab() {
    val app = LocalApp.current
    val loader = rememberLoader("batches") { batches() }
    var adding by remember { mutableStateOf(false) }
    TabScaffold(
        topBar = { Bar("Партии из Китая", subtitle = "Видите только вы") },
        fab = {
            ExtendedFloatingActionButton(
                onClick = { adding = true }, icon = { Icon(Icons.Default.Add, null) }, text = { Text("Партия") },
                containerColor = Navy, contentColor = Color.White,
            )
        },
    ) { pad ->
        LoadBox(loader, Modifier.padding(pad)) { list ->
            LazyColumn(contentPadding = ListPadding, verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if (list.isEmpty()) item { EmptyText("Партий пока нет. Нажмите «Партия», чтобы добавить поставку.") }
                items(list, key = { it.id }) { b ->
                    AppCard(onClick = { app.open(Screen.Batch(b.id)) }) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(b.name, fontWeight = FontWeight.Bold)
                                Text("${prettyDate(b.arrivedOn)} · позиций: ${b.itemsCount}", color = Muted, style = MaterialTheme.typography.bodySmall)
                            }
                            Column(horizontalAlignment = Alignment.End) {
                                Text(money(b.purchaseTotal.add(b.cargo), "USD"), fontWeight = FontWeight.Bold)
                                Text("карго ${money(b.cargo, "USD")}", color = Muted, style = MaterialTheme.typography.bodySmall)
                            }
                        }
                    }
                }
            }
        }
    }
    if (adding) BatchDialog(null) { adding = false }
}

@Composable
private fun BatchDialog(batch: BatchDetail?, onClose: () -> Unit) {
    val app = LocalApp.current
    var name by remember { mutableStateOf(batch?.name ?: "") }
    var date by remember { mutableStateOf(batch?.arrivedOn ?: today()) }
    var cargo by remember { mutableStateOf(batch?.cargo?.stripTrailingZeros()?.toPlainString()?.takeIf { it != "0" } ?: "") }
    var note by remember { mutableStateOf(batch?.note ?: "") }
    val busy = remember { mutableStateOf(false) }
    FormDialog(if (batch == null) "Новая партия" else "Партия", onClose, {
        var id = 0
        app.run(busy, done = "Сохранено", ok = {
            onClose()
            if (batch == null) app.open(Screen.Batch(id))
        }) { id = saveBatch(batch?.id, name.trim(), date, cargo.ifBlank { "0" }, note) }
    }, busy = busy.value, enabled = name.isNotBlank()) {
        TextField(name, { name = it }, "Название (например, «Декабрь, контейнер 1»)")
        DateField("Дата прихода", date, { date = it })
        NumField(cargo, { cargo = it }, "Карго за всю партию", suffix = "$")
        TextField(note, { note = it }, "Заметка", singleLine = false)
    }
}

@Composable
fun BatchScreen(id: Int) {
    val app = LocalApp.current
    val loader = rememberLoader("batch$id") { batch(id) }
    val catalog = rememberLoader("catalog") { catalog() }
    var editing by remember { mutableStateOf(false) }
    var adding by remember { mutableStateOf(false) }
    var deleting by remember { mutableStateOf<BatchItem?>(null) }
    val d = loader.data
    Scaffold(
        topBar = {
            Bar(d?.name ?: "Партия", back = true, subtitle = d?.let { prettyDate(it.arrivedOn) }) {
                if (d != null) IconButton(onClick = { editing = true }) { Icon(Icons.Default.Edit, "Изменить") }
            }
        },
        floatingActionButton = {
            ExtendedFloatingActionButton(
                onClick = { adding = true }, icon = { Icon(Icons.Default.Add, null) }, text = { Text("Товар") },
                containerColor = Navy, contentColor = Color.White,
            )
        },
    ) { pad ->
        LoadBox(loader, Modifier.padding(pad)) { b ->
            LazyColumn(contentPadding = ListPadding, verticalArrangement = Arrangement.spacedBy(8.dp)) {
                item {
                    HeroCard {
                        Text("Итого партия", color = Color.White.copy(alpha = 0.7f))
                        Text(money(b.purchaseTotal.add(b.cargo), "USD"), fontSize = 28.sp, fontWeight = FontWeight.Bold)
                        Spacer(Modifier.height(8.dp))
                        Row {
                            Column(Modifier.weight(1f)) {
                                Text("Закупка", color = Color.White.copy(alpha = 0.6f), fontSize = 12.sp)
                                Text(money(b.purchaseTotal, "USD"), fontWeight = FontWeight.SemiBold)
                            }
                            Column(Modifier.weight(1f)) {
                                Text("Карго", color = Color.White.copy(alpha = 0.6f), fontSize = 12.sp)
                                Text(money(b.cargo, "USD"), fontWeight = FontWeight.SemiBold)
                            }
                        }
                        b.note?.let { Spacer(Modifier.height(8.dp)); Text(it, color = Color.White.copy(alpha = 0.7f)) }
                    }
                }
                item { SectionTitle("Товары в партии (${b.items.size})") }
                items(b.items, key = { it.id }) { item -> BatchItemCard(item) { deleting = item } }
                if (b.items.isEmpty()) item { EmptyText("Добавьте товары: количество, цену закупки и цену продажи.") }
                item {
                    Text(
                        "Карго делится между товарами по сумме закупки, если у товара не указано своё карго. Курс для сумов: ${money(b.rate, "UZS")}.",
                        color = Muted, style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(4.dp),
                    )
                }
            }
        }
    }
    if (editing && d != null) BatchDialog(d) { editing = false }
    if (adding) BatchItemDialog(id, catalog.data?.products ?: emptyList()) { adding = false }
    deleting?.let { item ->
        ConfirmDialog("Удалить товар из партии?", item.productName, "Удалить", onDismiss = { deleting = null }) {
            app.run(done = "Удалено") { deleteBatchItem(item.id) }
        }
    }
}

@Composable
private fun BatchItemCard(i: BatchItem, onDelete: () -> Unit) {
    AppCard {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(i.productName, fontWeight = FontWeight.Bold)
                Text("${qty(i.qty)} ${i.unit} × ${money(i.purchasePrice, "USD")}", color = Muted, style = MaterialTheme.typography.bodySmall)
            }
            IconButton(onClick = onDelete) { Icon(Icons.Default.Delete, "Удалить", tint = Muted) }
        }
        KeyValue("Карго на 1 ${i.unit}", money(i.cargoPerUnit, "USD") + if (i.cargoManual != null) " (вручную)" else "")
        KeyValue("Себестоимость 1 ${i.unit}", money(i.landedPerUnit, "USD"), bold = true)
        if (i.salePrice != null) {
            KeyValue("Цена продажи", money(i.salePrice, i.saleCurrency) + if (i.saleCurrency == "UZS" && i.salePerUnitUsd != null) " ≈ ${money(i.salePerUnitUsd, "USD")}" else "")
        }
        i.marginPerUnitUsd?.let { m ->
            KeyValue(
                "Прибыль с 1 ${i.unit}", money(m, "USD"),
                valueColor = if (m.signum() >= 0) Emerald else DebtRed, bold = true,
            )
            KeyValue("Прибыль со всей партии", money(m.multiply(i.qty), "USD"), valueColor = if (m.signum() >= 0) Emerald else DebtRed)
        }
    }
}

@Composable
private fun BatchItemDialog(batchId: Int, products: List<Product>, onClose: () -> Unit) {
    val app = LocalApp.current
    var product by remember { mutableStateOf<Product?>(null) }
    var q by remember { mutableStateOf("") }
    var price by remember { mutableStateOf("") }
    var cargo by remember { mutableStateOf("") }
    var sale by remember { mutableStateOf("") }
    var saleCur by remember { mutableStateOf("UZS") }
    val busy = remember { mutableStateOf(false) }
    val valid = product != null && (parseNum(q)?.signum() ?: 0) > 0 && parseNum(price) != null
    FormDialog("Товар в партию", onClose, {
        val body = JSONObject().put("product_id", product!!.id).put("qty", q).put("purchase_price_usd", price)
            .put("sale_currency", saleCur)
        if (cargo.isNotBlank()) body.put("cargo_usd", cargo)
        if (sale.isNotBlank()) body.put("sale_price", sale)
        app.run(busy, done = "Добавлено", ok = onClose) { addBatchItem(batchId, body) }
    }, busy = busy.value, enabled = valid) {
        if (products.isEmpty()) Text("Сначала добавьте товары во вкладке «Товары».", color = DebtRed)
        ProductPicker(products, product, { product = it })
        NumField(q, { q = it }, "Количество", suffix = product?.unit ?: "шт")
        NumField(price, { price = it }, "Цена закупки за 1", suffix = "$")
        NumField(cargo, { cargo = it }, "Карго на этот товар (необязательно)", suffix = "$",
            supporting = "Пусто: карго партии разделится автоматически")
        Text("Цена продажи за 1 (необязательно)", style = MaterialTheme.typography.bodySmall, color = Muted)
        Choice(listOf("UZS" to "Сум", "USD" to "Доллар $"), saleCur, { saleCur = it })
        NumField(sale, { sale = it }, "Цена продажи", suffix = if (saleCur == "USD") "$" else "сум")
    }
}
