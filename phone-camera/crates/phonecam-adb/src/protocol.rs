//! Реализация протокола ADB Smart Socket (`127.0.0.1:5037`) без внешних обёрток.

use anyhow::{bail, Context, Result};
use phonecam_diagnostics::AdbTransportKind;
use serde::{Deserialize, Serialize};
use std::io::{Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::time::Duration;

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct AdbDeviceInfo {
    pub serial: String,
    pub state: String,
    pub model: Option<String>,
    pub product: Option<String>,
    pub transport_id: Option<String>,
    pub transport_kind: AdbTransportKind,
}

impl AdbDeviceInfo {
    pub fn is_online(&self) -> bool {
        self.state == "device"
    }
}

/// Формирует пакет ADB smart-socket: 4-символьная ASCII HEX длина + полезная нагрузка.
pub fn encode_adb_command(cmd: &str) -> Vec<u8> {
    let header = format!("{:04x}", cmd.len());
    let mut buf = Vec::with_capacity(4 + cmd.len());
    buf.extend_from_slice(header.as_bytes());
    buf.extend_from_slice(cmd.as_bytes());
    buf
}

/// Разбирает вывод `host:devices-l` в структурированный список устройств.
pub fn parse_devices_long(payload: &str) -> Vec<AdbDeviceInfo> {
    let mut devices = Vec::new();
    for raw_line in payload.lines() {
        let line = raw_line.trim();
        if line.is_empty() || line.starts_with('*') || line.starts_with("List of devices") {
            continue;
        }
        let mut tokens = line.split_whitespace();
        let Some(serial) = tokens.next() else {
            continue;
        };
        let Some(state) = tokens.next() else {
            continue;
        };

        let mut model = None;
        let mut product = None;
        let mut transport_id = None;
        for tok in tokens {
            if let Some(v) = tok.strip_prefix("model:") {
                model = Some(v.replace('_', " "));
            } else if let Some(v) = tok.strip_prefix("product:") {
                product = Some(v.to_string());
            } else if let Some(v) = tok.strip_prefix("transport_id:") {
                transport_id = Some(v.to_string());
            }
        }

        let transport_kind = if serial.contains(':') && !serial.starts_with("usb:") {
            AdbTransportKind::TcpWifi
        } else {
            AdbTransportKind::Usb
        };

        devices.push(AdbDeviceInfo {
            serial: serial.to_string(),
            state: state.to_string(),
            model,
            product,
            transport_id,
            transport_kind,
        });
    }
    devices
}

pub struct AdbWireClient {
    server_addr: SocketAddr,
    timeout: Duration,
}

impl AdbWireClient {
    pub fn new(server_addr: SocketAddr, timeout: Duration) -> Self {
        Self {
            server_addr,
            timeout,
        }
    }

    fn connect_socket(&self) -> Result<TcpStream> {
        let stream = TcpStream::connect_timeout(&self.server_addr, self.timeout)
            .with_context(|| format!("Не удалось подключиться к ADB серверу {}", self.server_addr))?;
        let _ = stream.set_nodelay(true);
        let _ = stream.set_read_timeout(Some(self.timeout));
        let _ = stream.set_write_timeout(Some(self.timeout));
        Ok(stream)
    }

    fn send_and_expect_okay(stream: &mut TcpStream, cmd: &str) -> Result<()> {
        let pkt = encode_adb_command(cmd);
        stream.write_all(&pkt)?;
        let mut status = [0u8; 4];
        stream.read_exact(&mut status)?;
        match &status {
            b"OKAY" => Ok(()),
            b"FAIL" => {
                let err_msg = Self::read_length_prefixed_string(stream)
                    .unwrap_or_else(|_| "неизвестная ошибка ADB".to_string());
                bail!("ADB вернул FAIL на '{}': {}", cmd, err_msg);
            }
            other => bail!(
                "Некорректный ответ протокола ADB на '{}': {:?}",
                cmd,
                String::from_utf8_lossy(other)
            ),
        }
    }

    fn read_length_prefixed_string(stream: &mut TcpStream) -> Result<String> {
        let mut len_hex = [0u8; 4];
        stream.read_exact(&mut len_hex)?;
        let len_str = std::str::from_utf8(&len_hex).context("Некорректный HEX заголовок ADB")?;
        let byte_len = usize::from_str_radix(len_str, 16)
            .with_context(|| format!("Невалидная длина пакета ADB: '{len_str}'"))?;
        let mut body = vec![0u8; byte_len];
        stream.read_exact(&mut body)?;
        Ok(String::from_utf8_lossy(&body).into_owned())
    }

    pub fn host_version(&self) -> Result<u32> {
        let mut sock = self.connect_socket()?;
        Self::send_and_expect_okay(&mut sock, "host:version")?;
        let hex_ver = Self::read_length_prefixed_string(&mut sock)?;
        let ver = u32::from_str_radix(hex_ver.trim(), 16).unwrap_or(0);
        Ok(ver)
    }

    pub fn list_devices(&self) -> Result<Vec<AdbDeviceInfo>> {
        let mut sock = self.connect_socket()?;
        Self::send_and_expect_okay(&mut sock, "host:devices-l")?;
        let body = Self::read_length_prefixed_string(&mut sock)?;
        Ok(parse_devices_long(&body))
    }

    pub fn connect_tcpip(&self, endpoint: &str) -> Result<String> {
        let mut sock = self.connect_socket()?;
        let cmd = format!("host:connect:{endpoint}");
        Self::send_and_expect_okay(&mut sock, &cmd)?;
        Self::read_length_prefixed_string(&mut sock)
    }

    pub fn switch_usb_to_tcpip(&self, serial: &str, port: u16) -> Result<()> {
        let mut sock = self.connect_socket()?;
        Self::send_and_expect_okay(&mut sock, &format!("host:transport:{serial}"))?;
        Self::send_and_expect_okay(&mut sock, &format!("tcpip:{port}"))?;
        Ok(())
    }

    pub fn setup_forward(&self, serial: &str, local_port: u16, abstract_name: &str) -> Result<()> {
        // ADB сохраняет port-forward после закрытия приложения. Удаляем возможный старый
        // маршрут на тот же порт (например, phonecam_stream из предыдущей версии), иначе
        // новая сессия может тихо уйти в screenrecord fallback.
        if let Ok(mut remove_sock) = self.connect_socket() {
            let _ = Self::send_and_expect_okay(
                &mut remove_sock,
                &format!("host-serial:{serial}:killforward:tcp:{local_port}"),
            );
        }
        let mut sock = self.connect_socket()?;
        let cmd = format!(
            "host-serial:{serial}:forward:tcp:{local_port};localabstract:{abstract_name}"
        );
        Self::send_and_expect_okay(&mut sock, &cmd)
    }

    /// Открывает потоковое shell-соединение с устройством (например, запуск камеры scrcpy-server или screenrecord).
    pub fn open_device_shell_stream(&self, serial: &str, shell_cmd: &str) -> Result<TcpStream> {
        let mut sock = self.connect_socket()?;
        Self::send_and_expect_okay(&mut sock, &format!("host:transport:{serial}"))?;
        Self::send_and_expect_okay(&mut sock, &format!("shell:{shell_cmd}"))?;
        let _ = sock.set_read_timeout(Some(Duration::from_millis(2500)));
        Ok(sock)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn adb_command_encoding_is_valid() {
        assert_eq!(encode_adb_command("host:version"), b"000chost:version");
    }

    #[test]
    fn parses_usb_and_wifi_devices() {
        let sample = "\
R58T12345AB            device product:dm1qxxx model:SM_S911B device:dm1q transport_id:2
192.168.1.50:5555      device product:husky model:Pixel_8_Pro device:husky transport_id:5
";
        let list = parse_devices_long(sample);
        assert_eq!(list.len(), 2);
        assert_eq!(list[0].serial, "R58T12345AB");
        assert_eq!(list[0].model.as_deref(), Some("SM S911B"));
        assert_eq!(list[0].transport_kind, AdbTransportKind::Usb);
        assert_eq!(list[1].serial, "192.168.1.50:5555");
        assert_eq!(list[1].transport_kind, AdbTransportKind::TcpWifi);
    }
}
