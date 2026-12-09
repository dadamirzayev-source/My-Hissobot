@file:OptIn(ExperimentalMaterial3Api::class)

package uz.hissobot.app.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.ShoppingCart
import androidx.compose.material.icons.filled.Star
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp

@Composable
fun AppRoot(app: AppState) {
    CompositionLocalProvider(LocalApp provides app) {
        Box(Modifier.fillMaxSize()) {
            if (!app.loggedIn) {
                LoginScreen()
            } else {
                val screen = app.stack.last()
                BackHandler(enabled = app.stack.size > 1 || app.tab != 0) {
                    if (app.stack.size > 1) app.back() else app.tab = 0
                }
                // key: у каждого экрана своё состояние (поля формы не переносятся)
                androidx.compose.runtime.key(app.stack.size, screen) {
                    when (screen) {
                        Screen.Home -> HomeScreen()
                        is Screen.Client -> ClientScreen(screen.id)
                        is Screen.AddOp -> AddOpScreen(screen)
                        is Screen.Batch -> BatchScreen(screen.id)
                        Screen.Rates -> RatesScreen()
                    }
                }
            }
            SnackbarHost(
                app.snackbar,
                Modifier.align(Alignment.BottomCenter).navigationBarsPadding().padding(bottom = 84.dp),
            )
        }
    }
}

private data class Tab(val title: String, val icon: ImageVector)

private val tabs = listOf(
    Tab("Клиенты", Icons.Default.Person),
    Tab("Товары", Icons.Default.ShoppingCart),
    Tab("Партии", Icons.AutoMirrored.Filled.List),
    Tab("Прибыль", Icons.Default.Star),
    Tab("Ещё", Icons.Default.Settings),
)

@Composable
fun HomeScreen() {
    val app = LocalApp.current
    val holder = rememberSaveableStateHolder()
    Scaffold(
        contentWindowInsets = WindowInsets(0, 0, 0, 0),
        bottomBar = {
            NavigationBar(containerColor = Color.White, tonalElevation = 0.dp) {
                tabs.forEachIndexed { i, t ->
                    NavigationBarItem(
                        selected = app.tab == i,
                        onClick = { app.tab = i },
                        icon = { Icon(t.icon, null) },
                        label = { Text(t.title) },
                        colors = NavigationBarItemDefaults.colors(
                            indicatorColor = androidx.compose.material3.MaterialTheme.colorScheme.secondaryContainer,
                        ),
                    )
                }
            }
        },
    ) { pad ->
        Box(Modifier.padding(pad)) {
            holder.SaveableStateProvider("tab${app.tab}") {
                when (app.tab) {
                    0 -> ClientsTab()
                    1 -> CatalogTab()
                    2 -> BatchesTab()
                    3 -> ProfitTab()
                    else -> MoreTab()
                }
            }
        }
    }
}

/** Верхняя панель экрана. */
@Composable
fun Bar(title: String, back: Boolean = false, subtitle: String? = null, actions: @Composable () -> Unit = {}) {
    val app = LocalApp.current
    TopAppBar(
        title = {
            androidx.compose.foundation.layout.Column {
                Text(title, fontWeight = FontWeight.Bold, maxLines = 1)
                if (subtitle != null) Text(subtitle, style = androidx.compose.material3.MaterialTheme.typography.bodySmall, color = Muted)
            }
        },
        navigationIcon = {
            if (back) IconButton(onClick = { app.back() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Назад") }
        },
        actions = { actions() },
        colors = TopAppBarDefaults.topAppBarColors(containerColor = androidx.compose.material3.MaterialTheme.colorScheme.background),
    )
}

/** Экран внутри вкладки: без двойных отступов от системных панелей. */
@Composable
fun TabScaffold(
    topBar: @Composable () -> Unit,
    fab: @Composable () -> Unit = {},
    content: @Composable (PaddingValues) -> Unit,
) {
    Scaffold(
        contentWindowInsets = WindowInsets(0, 0, 0, 0),
        topBar = topBar,
        floatingActionButton = fab,
        content = content,
    )
}
