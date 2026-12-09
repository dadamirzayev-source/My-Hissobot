@file:OptIn(ExperimentalMaterial3Api::class)

package uz.hissobot.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material.icons.filled.DateRange
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.MutableState
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.OffsetMapping
import androidx.compose.ui.text.input.TransformedText
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import uz.hissobot.app.Api
import uz.hissobot.app.ApiException
import uz.hissobot.app.Prefs
import uz.hissobot.app.Product
import uz.hissobot.app.isoToMillis
import uz.hissobot.app.millisToIso
import uz.hissobot.app.prettyDate
import java.math.BigDecimal

// ---------------- состояние приложения и навигация ----------------

sealed interface Screen {
    data object Home : Screen
    data class Client(val id: Int) : Screen
    data class AddOp(val clientId: Int, val clientName: String, val type: String) : Screen
    data class Batch(val id: Int) : Screen
    data object Rates : Screen
}

class AppState(val prefs: Prefs, val api: Api, private val scope: CoroutineScope) {
    var loggedIn by mutableStateOf(prefs.token != null)
    val snackbar = SnackbarHostState()
    val stack = mutableStateListOf<Screen>(Screen.Home)
    var tab by mutableIntStateOf(0)

    /** Растёт после каждого изменения данных: экраны перечитывают данные. */
    var tick by mutableIntStateOf(0)

    fun open(s: Screen) {
        stack.add(s)
    }

    fun back() {
        if (stack.size > 1) stack.removeAt(stack.lastIndex)
    }

    fun logout() {
        prefs.token = null
        loggedIn = false
        stack.clear()
        stack.add(Screen.Home)
        tab = 0
    }

    fun toast(msg: String) {
        scope.launch { snackbar.showSnackbar(msg) }
    }

    /** Выполнить действие на сервере: показать ошибку, если что-то не так. */
    fun run(busy: MutableState<Boolean>? = null, done: String? = null, ok: () -> Unit = {}, block: suspend Api.() -> Unit) {
        scope.launch {
            busy?.value = true
            try {
                api.block()
                tick++
                ok()
                done?.let { toast(it) }
            } catch (e: CancellationException) {
                throw e
            } catch (e: ApiException) {
                if (e.code == 401) logout() else toast(e.message ?: "Ошибка")
            } catch (e: Exception) {
                toast("Ошибка: ${e.message}")
            } finally {
                busy?.value = false
            }
        }
    }
}

val LocalApp = compositionLocalOf<AppState> { error("no app") }

// ---------------- загрузка данных ----------------

class Loader<T> {
    var data by mutableStateOf<T?>(null)
    var error by mutableStateOf<String?>(null)
    var loading by mutableStateOf(false)
    var version by mutableIntStateOf(0)
    fun reload() {
        version++
    }
}

@Composable
fun <T> rememberLoader(key: Any?, load: suspend Api.() -> T): Loader<T> {
    val app = LocalApp.current
    val loader = remember(key) { Loader<T>() }
    LaunchedEffect(loader, loader.version, app.tick) {
        loader.loading = true
        try {
            loader.data = app.api.load()
            loader.error = null
        } catch (e: CancellationException) {
            throw e
        } catch (e: ApiException) {
            if (e.code == 401) app.logout() else loader.error = e.message
        } catch (e: Exception) {
            loader.error = "Ошибка: ${e.message}"
        } finally {
            loader.loading = false
        }
    }
    return loader
}

@Composable
fun <T> LoadBox(loader: Loader<T>, modifier: Modifier = Modifier, content: @Composable (T) -> Unit) {
    val app = LocalApp.current
    val data = loader.data
    LaunchedEffect(loader.error) {
        if (loader.error != null && loader.data != null) app.toast(loader.error!!)
    }
    PullToRefreshBox(
        isRefreshing = loader.loading && data != null,
        onRefresh = { loader.reload() },
        modifier = modifier.fillMaxSize(),
    ) {
        when {
            data != null -> content(data)
            loader.error != null -> ErrorView(loader.error!!) { loader.reload() }
            else -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
        }
    }
}

@Composable
fun ErrorView(text: String, retry: () -> Unit) {
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(32.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Spacer(Modifier.height(80.dp))
        Text(text, textAlign = TextAlign.Center, style = MaterialTheme.typography.bodyLarge)
        Spacer(Modifier.height(16.dp))
        Button(onClick = retry) {
            Icon(Icons.Default.Refresh, null)
            Spacer(Modifier.size(8.dp))
            Text("Повторить")
        }
    }
}

// ---------------- оформление ----------------

@Composable
fun AppCard(modifier: Modifier = Modifier, onClick: (() -> Unit)? = null, content: @Composable ColumnScope.() -> Unit) {
    val colors = CardDefaults.cardColors(containerColor = Color.White)
    val elevation = CardDefaults.cardElevation(defaultElevation = 0.5.dp)
    if (onClick != null) {
        Card(onClick = onClick, modifier = modifier.fillMaxWidth(), colors = colors, elevation = elevation) {
            Column(Modifier.padding(16.dp), content = content)
        }
    } else {
        Card(modifier = modifier.fillMaxWidth(), colors = colors, elevation = elevation) {
            Column(Modifier.padding(16.dp), content = content)
        }
    }
}

/** Тёмная карточка-шапка с итогами. */
@Composable
fun HeroCard(content: @Composable ColumnScope.() -> Unit) {
    Surface(
        color = Navy,
        contentColor = Color.White,
        shape = RoundedCornerShape(22.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(20.dp), content = content)
    }
}

@Composable
fun SectionTitle(text: String, modifier: Modifier = Modifier) {
    Text(
        text.uppercase(),
        style = MaterialTheme.typography.labelMedium,
        color = Muted,
        letterSpacing = 1.sp,
        modifier = modifier.padding(start = 4.dp, top = 12.dp, bottom = 4.dp),
    )
}

/** Цвет долга: клиент должен = красный, переплата = зелёный. */
fun debtColor(v: BigDecimal): Color = when {
    v.signum() > 0 -> DebtRed
    v.signum() < 0 -> Emerald
    else -> Muted
}

@Composable
fun StatusChip(status: String, label: String) {
    val (bg, fg) = when (status) {
        "pending" -> Color(0xFFFFF4DB) to Amber
        "disputed" -> Color(0xFFFDE2E2) to DebtRed
        "cancelled" -> Color(0xFFEDEFF3) to Muted
        else -> Color(0xFFD5F5E8) to Color(0xFF047857)
    }
    Text(
        label,
        color = fg,
        style = MaterialTheme.typography.labelSmall,
        modifier = Modifier.background(bg, RoundedCornerShape(50)).padding(horizontal = 8.dp, vertical = 3.dp),
    )
}

@Composable
fun Avatar(name: String, color: Color = MaterialTheme.colorScheme.primaryContainer) {
    Box(Modifier.size(42.dp).background(color, CircleShape), contentAlignment = Alignment.Center) {
        Text(
            name.trim().take(1).uppercase(),
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onPrimaryContainer,
        )
    }
}

@Composable
fun EmptyText(text: String) {
    Text(
        text,
        color = Muted,
        textAlign = TextAlign.Center,
        modifier = Modifier.fillMaxWidth().padding(vertical = 32.dp, horizontal = 16.dp),
    )
}

@Composable
fun KeyValue(key: String, value: String, valueColor: Color = Color.Unspecified, bold: Boolean = false) {
    Row(Modifier.fillMaxWidth().padding(vertical = 3.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(key, color = Muted, modifier = Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
        Text(
            value,
            color = valueColor,
            fontWeight = if (bold) FontWeight.Bold else FontWeight.Medium,
            style = MaterialTheme.typography.bodyMedium,
        )
    }
}

val ListPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 8.dp, bottom = 96.dp)

// ---------------- экран блокировки ----------------

@Composable
fun LockScreen(onUnlock: () -> Unit) {
    Surface(color = Navy, contentColor = Color.White, modifier = Modifier.fillMaxSize()) {
        Column(
            Modifier.fillMaxSize().padding(32.dp),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Box(Modifier.size(84.dp).background(Color.White.copy(alpha = 0.1f), CircleShape), contentAlignment = Alignment.Center) {
                Icon(Icons.Default.Lock, null, modifier = Modifier.size(40.dp))
            }
            Spacer(Modifier.height(24.dp))
            Text("MY HISSOBOT", fontSize = 26.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(8.dp))
            Text("Приложение заблокировано", color = Color.White.copy(alpha = 0.7f))
            Spacer(Modifier.height(32.dp))
            Button(onClick = onUnlock, colors = androidx.compose.material3.ButtonDefaults.buttonColors(containerColor = Emerald)) {
                Text("Разблокировать", modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp))
            }
        }
    }
}

// ---------------- поля ввода ----------------

/** Оставить в числе только цифры, одну точку и (если можно) минус в начале. */
fun cleanNumber(t: String, allowNegative: Boolean = false): String {
    val sb = StringBuilder()
    var dot = false
    for (c in t) {
        when {
            c.isDigit() -> sb.append(c)
            (c == '.' || c == ',') && !dot -> {
                dot = true; sb.append('.')
            }
            c == '-' && allowNegative && sb.isEmpty() -> sb.append('-')
        }
    }
    return sb.toString()
}

/** Показывает 1200000 как «1 200 000» прямо при вводе. */
object GroupingTransformation : VisualTransformation {
    override fun filter(text: AnnotatedString): TransformedText {
        val s = text.text
        val start = if (s.startsWith("-")) 1 else 0
        val dot = s.indexOf('.').let { if (it < 0) s.length else it }
        val sb = StringBuilder()
        val o2t = IntArray(s.length + 1)
        val t2o = ArrayList<Int>()
        for (i in s.indices) {
            if (i > start && i < dot && (dot - i) % 3 == 0) {
                t2o.add(i); sb.append(' ')
            }
            o2t[i] = sb.length
            t2o.add(i)
            sb.append(s[i])
        }
        o2t[s.length] = sb.length
        t2o.add(s.length)
        return TransformedText(AnnotatedString(sb.toString()), object : OffsetMapping {
            override fun originalToTransformed(offset: Int) = o2t[offset.coerceIn(0, s.length)]
            override fun transformedToOriginal(offset: Int) = t2o[offset.coerceIn(0, t2o.size - 1)]
        })
    }
}

@Composable
fun NumField(
    value: String,
    onChange: (String) -> Unit,
    label: String,
    modifier: Modifier = Modifier,
    suffix: String? = null,
    allowNegative: Boolean = false,
    supporting: String? = null,
) {
    OutlinedTextField(
        value = value,
        onValueChange = { onChange(cleanNumber(it, allowNegative)) },
        label = { Text(label) },
        singleLine = true,
        visualTransformation = GroupingTransformation,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
        suffix = if (suffix != null) { { Text(suffix) } } else null,
        supportingText = if (supporting != null) { { Text(supporting) } } else null,
        modifier = modifier.fillMaxWidth(),
    )
}

@Composable
fun TextField(
    value: String,
    onChange: (String) -> Unit,
    label: String,
    modifier: Modifier = Modifier,
    keyboard: KeyboardType = KeyboardType.Text,
    singleLine: Boolean = true,
) {
    OutlinedTextField(
        value = value,
        onValueChange = onChange,
        label = { Text(label) },
        singleLine = singleLine,
        keyboardOptions = KeyboardOptions(keyboardType = keyboard),
        modifier = modifier.fillMaxWidth(),
    )
}

/** Поле, которое открывает выбор (товар, категория, дата). */
@Composable
fun PickerField(label: String, value: String, onClick: () -> Unit, modifier: Modifier = Modifier, icon: @Composable (() -> Unit)? = null) {
    Box(modifier.fillMaxWidth()) {
        OutlinedTextField(
            value = value,
            onValueChange = {},
            readOnly = true,
            label = { Text(label) },
            trailingIcon = icon ?: { Icon(Icons.Default.ArrowDropDown, null) },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        Box(Modifier.matchParentSize().padding(top = 8.dp).clickable(onClick = onClick))
    }
}

@Composable
fun DateField(label: String, isoDate: String, onChange: (String) -> Unit, modifier: Modifier = Modifier) {
    var open by remember { mutableStateOf(false) }
    PickerField(label, prettyDate(isoDate), { open = true }, modifier) { Icon(Icons.Default.DateRange, null) }
    if (open) {
        val state = rememberDatePickerState(initialSelectedDateMillis = isoToMillis(isoDate))
        DatePickerDialog(
            onDismissRequest = { open = false },
            confirmButton = {
                TextButton(onClick = {
                    state.selectedDateMillis?.let { onChange(millisToIso(it)) }
                    open = false
                }) { Text("Готово") }
            },
            dismissButton = { TextButton(onClick = { open = false }) { Text("Отмена") } },
        ) { DatePicker(state = state) }
    }
}

/** Выбор из нескольких вариантов кнопками в ряд. */
@Composable
fun Choice(options: List<Pair<String, String>>, selected: String, onSelect: (String) -> Unit, modifier: Modifier = Modifier) {
    Row(modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        for ((key, label) in options) {
            val on = key == selected
            Surface(
                onClick = { onSelect(key) },
                shape = RoundedCornerShape(12.dp),
                color = if (on) Navy else Color.White,
                contentColor = if (on) Color.White else MaterialTheme.colorScheme.onSurface,
                border = if (on) null else androidx.compose.foundation.BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                modifier = Modifier.weight(1f).heightIn(min = 44.dp),
            ) {
                Box(contentAlignment = Alignment.Center, modifier = Modifier.padding(8.dp)) {
                    Text(label, textAlign = TextAlign.Center, fontWeight = FontWeight.Medium, style = MaterialTheme.typography.bodyMedium)
                }
            }
        }
    }
}

// ---------------- диалоги ----------------

@Composable
fun FormDialog(
    title: String,
    onDismiss: () -> Unit,
    onConfirm: () -> Unit,
    confirmText: String = "Сохранить",
    busy: Boolean = false,
    enabled: Boolean = true,
    content: @Composable ColumnScope.() -> Unit,
) {
    AlertDialog(
        onDismissRequest = { if (!busy) onDismiss() },
        title = { Text(title) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp), content = content)
        },
        confirmButton = {
            Button(onClick = onConfirm, enabled = enabled && !busy) {
                if (busy) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp, color = Color.White)
                else Text(confirmText)
            }
        },
        dismissButton = { TextButton(onClick = onDismiss, enabled = !busy) { Text("Отмена") } },
        containerColor = Color.White,
    )
}

@Composable
fun ConfirmDialog(title: String, text: String, yes: String, onDismiss: () -> Unit, onYes: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = { Text(text) },
        confirmButton = {
            Button(onClick = { onDismiss(); onYes() }, colors = androidx.compose.material3.ButtonDefaults.buttonColors(containerColor = DebtRed)) {
                Text(yes)
            }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Нет") } },
        containerColor = Color.White,
    )
}

/** Список для выбора с поиском (товары, категории). */
@Composable
fun <T> PickDialog(
    title: String,
    items: List<T>,
    label: (T) -> String,
    sub: (T) -> String? = { null },
    onPick: (T) -> Unit,
    onDismiss: () -> Unit,
    extra: (@Composable () -> Unit)? = null,
) {
    var q by remember { mutableStateOf("") }
    Dialog(onDismissRequest = onDismiss) {
        Surface(shape = RoundedCornerShape(24.dp), color = Color.White, modifier = Modifier.fillMaxWidth().heightIn(max = 560.dp)) {
            Column(Modifier.padding(vertical = 16.dp)) {
                Text(title, style = MaterialTheme.typography.titleLarge, modifier = Modifier.padding(horizontal = 20.dp))
                if (items.size > 6) {
                    OutlinedTextField(
                        value = q, onValueChange = { q = it }, singleLine = true,
                        placeholder = { Text("Поиск") }, leadingIcon = { Icon(Icons.Default.Search, null) },
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp),
                    )
                }
                val shown = items.filter { q.isBlank() || label(it).contains(q.trim(), ignoreCase = true) || (sub(it)?.contains(q.trim(), true) == true) }
                LazyColumn(Modifier.weight(1f, fill = false)) {
                    items(shown) { item ->
                        Column(
                            Modifier.fillMaxWidth().clickable { onPick(item) }.padding(horizontal = 20.dp, vertical = 12.dp)
                        ) {
                            Text(label(item), style = MaterialTheme.typography.bodyLarge)
                            sub(item)?.let { Text(it, color = Muted, style = MaterialTheme.typography.bodySmall) }
                        }
                        HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                    }
                    if (shown.isEmpty()) item { EmptyText("Ничего не найдено") }
                }
                if (extra != null) Box(Modifier.padding(horizontal = 12.dp)) { extra() }
                Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp), horizontalArrangement = Arrangement.End) {
                    TextButton(onClick = onDismiss) { Text("Закрыть") }
                }
            }
        }
    }
}

@Composable
fun ProductPicker(products: List<Product>, selected: Product?, onPick: (Product) -> Unit, modifier: Modifier = Modifier) {
    var open by remember { mutableStateOf(false) }
    PickerField("Товар", selected?.name ?: "Выберите товар", { open = true }, modifier)
    if (open) {
        PickDialog(
            title = "Товар",
            items = products,
            label = { it.name },
            sub = { listOfNotNull(it.categoryName, it.unit).joinToString(" · ") },
            onPick = { onPick(it); open = false },
            onDismiss = { open = false },
        )
    }
}

@Composable
fun SecondaryButton(text: String, onClick: () -> Unit, modifier: Modifier = Modifier) {
    OutlinedButton(onClick = onClick, modifier = modifier) { Text(text) }
}
