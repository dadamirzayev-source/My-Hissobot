package uz.hissobot.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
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
import uz.hissobot.app.Category
import uz.hissobot.app.Product

@Composable
fun CatalogTab() {
    val loader = rememberLoader("catalog") { catalog() }
    var menu by remember { mutableStateOf(false) }
    var addCategory by remember { mutableStateOf(false) }
    var addProductIn by remember { mutableStateOf<Category?>(null) }
    var addProduct by remember { mutableStateOf(false) }

    TabScaffold(
        topBar = { Bar("Товары", subtitle = "Категории и товары") },
        fab = {
            Column {
                ExtendedFloatingActionButton(
                    onClick = { menu = true },
                    icon = { Icon(Icons.Default.Add, null) },
                    text = { Text("Добавить") },
                    containerColor = Navy, contentColor = Color.White,
                )
                DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                    DropdownMenuItem(text = { Text("Новый товар") }, onClick = { menu = false; addProductIn = null; addProduct = true })
                    DropdownMenuItem(text = { Text("Новая категория") }, onClick = { menu = false; addCategory = true })
                }
            }
        },
    ) { pad ->
        LoadBox(loader, Modifier.padding(pad)) { c ->
            val groups: List<Pair<Category?, List<Product>>> =
                c.categories.map { cat -> cat to c.products.filter { it.categoryId == cat.id } } +
                    listOf<Pair<Category?, List<Product>>>(null to c.products.filter { it.categoryId == null }).filter { it.second.isNotEmpty() }
            LazyColumn(contentPadding = ListPadding, verticalArrangement = Arrangement.spacedBy(10.dp)) {
                if (groups.isEmpty()) item { EmptyText("Пока пусто. Сначала добавьте категорию, затем товары.") }
                for ((cat, list) in groups) {
                    item(key = "c${cat?.id}") {
                        AppCard {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(cat?.name ?: "Без категории", fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                                Text("${list.size}", color = Muted)
                            }
                            if (list.isNotEmpty()) Spacer(Modifier.padding(top = 6.dp))
                            list.forEachIndexed { i, p ->
                                if (i > 0) HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                                Row(Modifier.fillMaxWidth().padding(vertical = 10.dp)) {
                                    Text(p.name, modifier = Modifier.weight(1f))
                                    Text(p.unit, color = Muted)
                                }
                            }
                            if (cat != null) {
                                androidx.compose.material3.TextButton(onClick = { addProductIn = cat; addProduct = true }) {
                                    Icon(Icons.Default.Add, null); Spacer(Modifier.width(4.dp)); Text("Товар в «${cat.name}»")
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    if (addCategory) CategoryDialog { addCategory = false }
    if (addProduct) ProductDialog(loader.data?.categories ?: emptyList(), addProductIn) { addProduct = false }
}

@Composable
private fun CategoryDialog(onClose: () -> Unit) {
    val app = LocalApp.current
    var name by remember { mutableStateOf("") }
    val busy = remember { mutableStateOf(false) }
    FormDialog("Новая категория", onClose, {
        app.run(busy, done = "Категория добавлена", ok = onClose) { createCategory(name.trim()) }
    }, busy = busy.value, enabled = name.isNotBlank()) {
        TextField(name, { name = it }, "Название")
    }
}

@Composable
private fun ProductDialog(categories: List<Category>, initial: Category?, onClose: () -> Unit) {
    val app = LocalApp.current
    var name by remember { mutableStateOf("") }
    var unit by remember { mutableStateOf("шт") }
    var cat by remember { mutableStateOf(initial) }
    var pick by remember { mutableStateOf(false) }
    val busy = remember { mutableStateOf(false) }
    FormDialog("Новый товар", onClose, {
        app.run(busy, done = "Товар добавлен", ok = onClose) { createProduct(name.trim(), cat?.id, unit.trim()) }
    }, busy = busy.value, enabled = name.isNotBlank()) {
        TextField(name, { name = it }, "Название")
        PickerField("Категория", cat?.name ?: "Без категории", { pick = true })
        TextField(unit, { unit = it }, "Единица (шт, кг, м, коробка)")
    }
    if (pick) {
        PickDialog<Category?>(
            title = "Категория",
            items = listOf<Category?>(null) + categories,
            label = { it?.name ?: "Без категории" },
            onPick = { cat = it; pick = false },
            onDismiss = { pick = false },
        )
    }
}
