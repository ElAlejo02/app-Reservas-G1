const API_URL = "http://127.0.0.1:8000";

// Referencias a los dos formularios y botones de cambio
const formLogin = document.getElementById("form-login");
const formRegistro = document.getElementById("form-registro");
const btnIrRegistro = document.getElementById("btn-ir-registro");
const btnIrLogin = document.getElementById("btn-ir-login");
const mensajeEstado = document.getElementById("mensaje-estado");
const cajaReserva = document.getElementById("resumen-reserva-pendiente");

// 1. Verificar si existe una reserva guardada desde Vuelos.html
const reservaGuardada = localStorage.getItem("reservaPendiente");
if (reservaGuardada) {
    const datos = JSON.parse(reservaGuardada);
    cajaReserva.style.display = "block";
    cajaReserva.innerHTML = `
        <strong>Reserva seleccionada:</strong> ${datos.servicio}<br>
        Destino: ${datos.destino} | Fecha: ${datos.fecha} | Personas: ${datos.personas}
    `;
}

// 2. Alternar hacia el formulario de Crear Cuenta
btnIrRegistro.addEventListener("click", () => {
    formLogin.style.display = "none";
    formRegistro.style.display = "block";
    mensajeEstado.style.display = "none";
});

// 3. Alternar hacia el formulario de Iniciar Sesión
btnIrLogin.addEventListener("click", () => {
    formRegistro.style.display = "none";
    formLogin.style.display = "block";
    mensajeEstado.style.display = "none";
});

// Envía los datos a la API. Si la API responde con error, lanza su mensaje.
async function enviarALaApi(ruta, cuerpo) {
    let respuesta;
    try {
        respuesta = await fetch(`${API_URL}${ruta}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(cuerpo)
        });
    } catch (error) {
        throw new Error("No se pudo conectar con la API (puerto 8000).");
    }

    const datos = await respuesta.json();
    if (!respuesta.ok) {
        const detalle = Array.isArray(datos.detail) ? datos.detail[0].msg : datos.detail;
        throw new Error(detalle || "Revisa los datos ingresados.");
    }
    return datos;
}

function mostrarMensaje(texto) {
    mensajeEstado.style.display = "block";
    mensajeEstado.textContent = texto;
}

// 4. Procesar envío de Inicio de Sesión (POST /auth/login)
formLogin.addEventListener("submit", async (e) => {
    e.preventDefault();

    try {
        const sesion = await enviarALaApi("/auth/login", {
            correo: document.getElementById("login-usuario").value.trim(),
            clave: document.getElementById("login-password").value
        });

        // Guardamos la sesión para que cotizador.html deje entrar al asesor
        localStorage.setItem("token", sesion.access_token);
        localStorage.setItem("usuarioActivo", JSON.stringify(sesion.usuario));
        localStorage.removeItem("reservaPendiente");
        mostrarMensaje(`Bienvenido de nuevo, ${sesion.usuario.nombre}. Ingresando al módulo de cotizaciones...`);

        // Redirige a la página de cotizaciones después de 1 segundo
        setTimeout(() => {
            window.location.href = "cotizador.html";
        }, 1000);
    } catch (error) {
        mostrarMensaje(error.message);
    }
});

// 5. Procesar envío de Registro Nuevo (POST /auth/registro)
formRegistro.addEventListener("submit", async (e) => {
    e.preventDefault();

    try {
        const usuario = await enviarALaApi("/auth/registro", {
            nombre: document.getElementById("reg-nombre").value.trim(),
            correo: document.getElementById("reg-correo").value.trim(),
            clave: document.getElementById("reg-password").value
        });

        formRegistro.reset();
        formRegistro.style.display = "none";
        formLogin.style.display = "block";
        mostrarMensaje(`Cuenta creada para ${usuario.nombre}. Ahora inicia sesión.`);
    } catch (error) {
        mostrarMensaje(error.message);
    }
});
