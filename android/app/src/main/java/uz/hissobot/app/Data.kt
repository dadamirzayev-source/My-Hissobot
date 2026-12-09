package uz.hissobot.app

import android.content.Context
import android.os.Build
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.math.BigDecimal
import java.math.RoundingMode
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.text.DecimalFormat
import java.text.DecimalFormatSymbols
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Locale
import java.util.TimeZone

const val DEFAULT_SERVER = "http://188.227.106.113:8010"

// ---------------- настройки ----------------

class Prefs(context: Context) {
    private val sp = context.getSharedPreferences("hissobot_native", Context.MODE_PRIVATE)

    var serverUrl: String
        get() = sp.getString("server_url", DEFAULT_SERVER) ?: DEFAULT_SERVER
        set(v) = sp.edit().putString("server_url", v).apply()

    var token: String?
        get() = sp.getString("token", null)
        set(v) = sp.edit().putString("token", v).apply()

    var lastCurrency: String
        get() = sp.getString("last_currency", "USD") ?: "USD"
        set(v) = sp.edit().putString("last_currency", v).apply()
}

// ---------------- сеть ----------------

class ApiException(val code: Int, message: String) : Exception(message)

class Api(private val prefs: Prefs) {

    private suspend fun call(method: String, path: String, body: JSONObject? = null): String =
        withContext(Dispatchers.IO) {
            val base = prefs.serverUrl.trim().trimEnd('/')
            val conn = try {
                URL(base + path).openConnection() as HttpURLConnection
            } catch (e: Exception) {
                throw ApiException(0, "Неверный адрес сервера")
            }
            try {
                conn.requestMethod = method
                conn.connectTimeout = 15000
                conn.readTimeout = 30000
                conn.setRequestProperty("Accept", "application/json")
                conn.setRequestProperty("User-Agent", "MY HISSOBOT Android (${Build.MANUFACTURER} ${Build.MODEL})")
                prefs.token?.let { conn.setRequestProperty("Authorization", "Bearer $it") }
                if (body != null) {
                    conn.doOutput = true
                    conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
                    conn.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
                }
                val code = conn.responseCode
                val stream = if (code in 200..299) conn.inputStream else conn.errorStream
                val text = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() } ?: ""
                if (code !in 200..299) throw ApiException(code, errorText(code, text))
                text
            } catch (e: IOException) {
                throw ApiException(0, "Нет связи с сервером. Проверьте интернет.")
            } finally {
                conn.disconnect()
            }
        }

    private fun errorText(code: Int, text: String): String {
        val detail = try {
            JSONObject(text).opt("detail")
        } catch (e: Exception) {
            null
        }
        return when {
            detail is String && detail.isNotBlank() -> detail
            code == 422 -> "Проверьте введённые данные"
            code == 401 -> "Нужно войти заново"
            code == 404 -> "Не найдено. Возможно, сервер не обновлён."
            else -> "Ошибка сервера ($code)"
        }
    }

    private suspend fun get(path: String) = JSONObject(call("GET", path))
    private suspend fun getArr(path: String) = JSONArray(call("GET", path))
    private suspend fun post(path: String, body: JSONObject? = JSONObject()) = JSONObject(call("POST", path, body))
    private suspend fun put(path: String, body: JSONObject) = JSONObject(call("PUT", path, body))

    // вход
    suspend fun login(password: String) = post("/api/login", JSONObject().put("password", password))
    suspend fun loginStatus(id: String) = get("/api/login/status?request_id=" + URLEncoder.encode(id, "UTF-8"))

    // клиенты
    suspend fun dashboard() = Dashboard.from(get("/api/dashboard"))
    suspend fun client(id: Int) = ClientDetail.from(get("/api/clients/$id"))
    suspend fun createClient(name: String, phone: String, note: String) =
        post("/api/clients", JSONObject().put("name", name).put("phone", phone).put("note", note)).getInt("id")

    suspend fun editClient(id: Int, name: String, phone: String, note: String) {
        put("/api/clients/$id", JSONObject().put("name", name).put("phone", phone).put("note", note))
    }

    suspend fun addOperation(clientId: Int, body: JSONObject) {
        post("/api/clients/$clientId/ops", body)
    }

    suspend fun cancelOp(id: Int) {
        post("/api/ops/$id/cancel")
    }

    suspend fun confirmOp(id: Int) {
        post("/api/ops/$id/confirm")
    }

    // каталог
    suspend fun catalog() = Catalog.from(get("/api/catalog"))
    suspend fun createCategory(name: String) {
        post("/api/categories", JSONObject().put("name", name))
    }

    suspend fun createProduct(name: String, categoryId: Int?, unit: String) {
        post("/api/products", JSONObject().put("name", name).put("category_id", categoryId ?: JSONObject.NULL).put("unit", unit))
    }

    // партии
    suspend fun batches() = getArr("/api/batches").objects().map { BatchRow.from(it) }
    suspend fun batch(id: Int) = BatchDetail.from(get("/api/batches/$id"))
    suspend fun saveBatch(id: Int?, name: String, date: String, cargo: String, note: String): Int {
        val body = JSONObject().put("name", name).put("arrived_on", date).put("cargo_cost_usd", cargo).put("note", note)
        return if (id == null) post("/api/batches", body).getInt("id") else put("/api/batches/$id", body).getInt("id")
    }

    suspend fun addBatchItem(batchId: Int, body: JSONObject) {
        post("/api/batches/$batchId/items", body)
    }

    suspend fun deleteBatchItem(id: Int) {
        call("DELETE", "/api/batch-items/$id")
    }

    // прибыль и курс
    suspend fun profit(from: String, to: String) = Profit.from(
        get("/api/profit?date_from=$from&date_to=$to")
    )

    suspend fun rates() = Rates.from(get("/api/rates"))
    suspend fun setRate(date: String, value: String) {
        post("/api/rates", JSONObject().put("date", date).put("usd_uzs", value))
    }

    suspend fun refreshRate() {
        post("/api/rates/refresh")
    }
}

// ---------------- модели ----------------

fun JSONArray.objects(): List<JSONObject> = (0 until length()).map { getJSONObject(it) }
fun JSONObject.str(key: String): String? = if (isNull(key)) null else optString(key)
fun JSONObject.dec(key: String): BigDecimal? = str(key)?.let { it.toBigDecimalOrNull() }
fun JSONObject.intOrNull(key: String): Int? = if (isNull(key) || !has(key)) null else getInt(key)

data class Balance(val usd: BigDecimal, val uzs: BigDecimal, val totalUsd: BigDecimal?) {
    companion object {
        fun from(o: JSONObject) = Balance(o.dec("usd") ?: BigDecimal.ZERO, o.dec("uzs") ?: BigDecimal.ZERO, o.dec("total_usd"))
    }
}

data class ClientInfo(val id: Int, val name: String, val phone: String?, val note: String?, val botConnected: Boolean) {
    companion object {
        fun from(o: JSONObject) = ClientInfo(
            o.getInt("id"), o.getString("name"), o.str("phone"), o.str("note"), o.optBoolean("bot_connected")
        )
    }
}

data class ClientRow(val info: ClientInfo, val balance: Balance)

data class Op(
    val id: Int, val clientId: Int, val date: String, val type: String, val typeLabel: String,
    val currency: String, val amount: BigDecimal, val signedAmount: BigDecimal, val rate: BigDecimal?,
    val productName: String?, val qty: BigDecimal?, val price: BigDecimal?, val note: String?,
    val status: String, val statusLabel: String, val clientComment: String?, val clientName: String?,
) {
    companion object {
        fun from(o: JSONObject) = Op(
            o.getInt("id"), o.getInt("client_id"), o.getString("date"), o.getString("type"),
            o.getString("type_label"), o.getString("currency"), o.dec("amount")!!, o.dec("signed_amount")!!,
            o.dec("rate"), o.str("product_name"), o.dec("qty"), o.dec("price"), o.str("note"),
            o.getString("status"), o.getString("status_label"), o.str("client_comment"), o.str("client_name"),
        )
    }
}

data class Dashboard(
    val rate: BigDecimal?, val total: Balance, val clients: List<ClientRow>, val attention: List<Op>,
) {
    companion object {
        fun from(o: JSONObject) = Dashboard(
            o.dec("rate"), Balance.from(o.getJSONObject("total")),
            o.getJSONArray("clients").objects().map { ClientRow(ClientInfo.from(it), Balance.from(it.getJSONObject("balance"))) },
            o.getJSONArray("attention").objects().map { Op.from(it) },
        )
    }
}

data class ClientDetail(
    val client: ClientInfo, val balance: Balance, val rate: BigDecimal?, val inviteLink: String?,
    val inviteCode: String, val history: List<Op>,
) {
    companion object {
        fun from(o: JSONObject) = ClientDetail(
            ClientInfo.from(o.getJSONObject("client")), Balance.from(o.getJSONObject("balance")), o.dec("rate"),
            o.str("invite_link"), o.getString("invite_code"), o.getJSONArray("history").objects().map { Op.from(it) },
        )
    }
}

data class Category(val id: Int, val name: String)
data class Product(val id: Int, val name: String, val unit: String, val categoryId: Int?, val categoryName: String?)

data class Catalog(val categories: List<Category>, val products: List<Product>) {
    companion object {
        fun from(o: JSONObject) = Catalog(
            o.getJSONArray("categories").objects().map { Category(it.getInt("id"), it.getString("name")) },
            o.getJSONArray("products").objects().map {
                Product(it.getInt("id"), it.getString("name"), it.optString("unit", "шт"), it.intOrNull("category_id"), it.str("category_name"))
            },
        )
    }
}

data class BatchRow(
    val id: Int, val name: String, val arrivedOn: String, val cargo: BigDecimal, val itemsCount: Int,
    val purchaseTotal: BigDecimal, val note: String?,
) {
    companion object {
        fun from(o: JSONObject) = BatchRow(
            o.getInt("id"), o.getString("name"), o.getString("arrived_on"), o.dec("cargo_cost_usd") ?: BigDecimal.ZERO,
            o.optInt("items_count"), o.dec("purchase_total_usd") ?: BigDecimal.ZERO, o.str("note"),
        )
    }
}

data class BatchItem(
    val id: Int, val productName: String, val unit: String, val qty: BigDecimal, val purchasePrice: BigDecimal,
    val cargoManual: BigDecimal?, val cargoTotal: BigDecimal, val cargoPerUnit: BigDecimal, val landedPerUnit: BigDecimal,
    val salePrice: BigDecimal?, val saleCurrency: String, val salePerUnitUsd: BigDecimal?, val marginPerUnitUsd: BigDecimal?,
)

data class BatchDetail(
    val id: Int, val name: String, val arrivedOn: String, val cargo: BigDecimal, val note: String?,
    val rate: BigDecimal?, val purchaseTotal: BigDecimal, val items: List<BatchItem>,
) {
    companion object {
        fun from(o: JSONObject) = BatchDetail(
            o.getInt("id"), o.getString("name"), o.getString("arrived_on"), o.dec("cargo_cost_usd") ?: BigDecimal.ZERO,
            o.str("note"), o.dec("rate"), o.dec("purchase_total_usd") ?: BigDecimal.ZERO,
            o.getJSONArray("items").objects().map {
                BatchItem(
                    it.getInt("id"), it.getString("product_name"), it.optString("unit", "шт"), it.dec("qty")!!,
                    it.dec("purchase_price_usd")!!, it.dec("cargo_usd"), it.dec("cargo_total")!!, it.dec("cargo_per_unit")!!,
                    it.dec("landed_per_unit")!!, it.dec("sale_price"), it.optString("sale_currency", "UZS"),
                    it.dec("sale_per_unit_usd"), it.dec("margin_per_unit_usd"),
                )
            },
        )
    }
}

data class ProfitRow(
    val productName: String, val unit: String, val qty: BigDecimal, val revenue: BigDecimal, val cost: BigDecimal,
    val profit: BigDecimal, val noCost: Boolean, val noRate: Int,
)

data class Profit(val revenue: BigDecimal, val cost: BigDecimal, val profit: BigDecimal, val rows: List<ProfitRow>) {
    companion object {
        fun from(o: JSONObject) = Profit(
            o.dec("revenue_usd")!!, o.dec("cost_usd")!!, o.dec("profit_usd")!!,
            o.getJSONArray("rows").objects().map {
                ProfitRow(
                    it.getString("product_name"), it.optString("unit", "шт"), it.dec("qty")!!, it.dec("revenue_usd")!!,
                    it.dec("cost_usd")!!, it.dec("profit_usd")!!, it.optBoolean("no_cost"), it.optInt("no_rate"),
                )
            },
        )
    }
}

data class RateRow(val date: String, val value: BigDecimal, val source: String)
data class Rates(val today: BigDecimal?, val rows: List<RateRow>) {
    companion object {
        fun from(o: JSONObject) = Rates(
            o.dec("today"),
            o.getJSONArray("rows").objects().map { RateRow(it.getString("date"), it.dec("usd_uzs")!!, it.getString("source")) },
        )
    }
}

// ---------------- форматирование ----------------

private val symbols = DecimalFormatSymbols(Locale.US).apply {
    groupingSeparator = ' '
    decimalSeparator = '.'
}
private val fmt0 = DecimalFormat("#,##0", symbols)
private val fmt2 = DecimalFormat("#,##0.00", symbols)
private val fmtQ = DecimalFormat("#,##0.###", symbols)

fun money(v: BigDecimal?, currency: String): String {
    if (v == null) return "—"
    val minus = if (v.signum() < 0) "−" else ""
    val a = v.abs()
    return if (currency == "UZS") minus + fmt0.format(a.setScale(0, RoundingMode.HALF_UP)) + " сум"
    else "$minus$" + fmt2.format(a.setScale(2, RoundingMode.HALF_UP))
}

fun qty(v: BigDecimal?): String = if (v == null) "—" else fmtQ.format(v)

/** Число из поля ввода: "1 200 000,5" -> "1200000.5" или null. */
fun parseNum(text: String): BigDecimal? =
    text.replace(" ", "").replace(" ", "").replace(",", ".").trim().toBigDecimalOrNull()

private fun iso() = SimpleDateFormat("yyyy-MM-dd", Locale.US).apply { timeZone = TimeZone.getTimeZone("UTC") }
private val months = listOf("янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек")

fun today(): String = SimpleDateFormat("yyyy-MM-dd", Locale.US).format(java.util.Date())

/** "2026-12-09" -> "9 дек 2026" */
fun prettyDate(isoDate: String?): String {
    if (isoDate == null) return "—"
    val p = isoDate.split("-")
    if (p.size != 3) return isoDate
    val m = p[1].toIntOrNull() ?: return isoDate
    return "${p[2].trimStart('0')} ${months[m - 1]} ${p[0]}"
}

fun isoToMillis(isoDate: String): Long? = try {
    iso().parse(isoDate)?.time
} catch (e: Exception) {
    null
}

fun millisToIso(ms: Long): String = iso().format(java.util.Date(ms))

/** Периоды для отчёта о прибыли: (from, to) в ISO, пустая строка = без границы. */
fun periodRange(kind: Int): Pair<String, String> {
    val c = Calendar.getInstance()
    val f = SimpleDateFormat("yyyy-MM-dd", Locale.US)
    return when (kind) {
        1 -> { // этот месяц
            c.set(Calendar.DAY_OF_MONTH, 1); f.format(c.time) to ""
        }
        2 -> { // прошлый месяц
            c.set(Calendar.DAY_OF_MONTH, 1); c.add(Calendar.MONTH, -1)
            val from = f.format(c.time)
            c.set(Calendar.DAY_OF_MONTH, c.getActualMaximum(Calendar.DAY_OF_MONTH))
            from to f.format(c.time)
        }
        3 -> { // этот год
            c.set(Calendar.DAY_OF_YEAR, 1); f.format(c.time) to ""
        }
        else -> "" to ""
    }
}
