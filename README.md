# oci-free-vm

Script tự động thử tạo VM **Always Free Ampere A1** (`VM.Standard.A1.Flex`, mặc định 4 OCPU / 24 GB RAM, Ubuntu 24.04 Minimal aarch64, boot volume 200 GB) trên Oracle Cloud. Khi OCI báo "Out of capacity", script cứ chờ rồi thử lại cho đến khi tạo được.

Nếu trong tài khoản chưa có VCN thì script tự tạo VCN, internet gateway và public subnet. Nếu đã có sẵn một instance A1 thì script dừng luôn, không tạo thêm.

## 1. Cài đặt

Cần Python 3.8 trở lên.

```bash
pip install oci
```

## 2. Cấu hình OCI API key

1. Vào OCI Console → **Profile** (góc phải trên) → **My profile** → **API keys** → **Add API key**.
2. Chọn **Generate API key pair**, tải file private key (`.pem`) về rồi bấm **Add**.
3. Copy đoạn cấu hình mà Console hiển thị vào file `~/.oci/config` (trên Windows: `C:\Users\<tên>\.oci\config`):

```ini
[DEFAULT]
user=ocid1.user.oc1..xxxx
fingerprint=xx:xx:...
tenancy=ocid1.tenancy.oc1..xxxx
region=ap-singapore-1
key_file=~/.oci/oci_api_key.pem
```

4. Đặt file `.pem` đúng đường dẫn ghi ở `key_file`.

Script dùng profile `DEFAULT` và tạo mọi tài nguyên trong root compartment (tenancy).

## 3. SSH key

Script cần một **public key** để cài vào VM. Mặc định script đọc file `ssh_key_from_console.pub` đặt **cùng thư mục với `create_vm.py`**. Repo không kèm sẵn file này, bạn phải tự tạo theo một trong hai cách dưới đây.

Hai file key được lưu ở hai chỗ khác nhau:

| File | Lưu ở đâu | Dùng để |
|------|-----------|---------|
| Public key (`.pub`) | `oci-free-vm/ssh_key_from_console.pub` | Script cài key này vào VM |
| Private key (`.key`) | `~/.ssh/oracle_vps.key` (Windows: `C:\Users\<tên>\.ssh\oracle_vps.key`) | Bạn dùng để SSH vào VM. **Tuyệt đối không chia sẻ hay commit file này.** |

### Cách 1: Lấy key từ OCI Console

1. Vào OCI Console → **Compute** → **Instances** → **Create instance**.
2. Kéo xuống mục **Add SSH keys**, chọn **Generate a key pair for me**.
3. Bấm **Save private key** và **Save public key** để tải cả hai file về (tên mặc định dạng `ssh-key-YYYY-MM-DD.key` và `ssh-key-YYYY-MM-DD.key.pub`).
4. Bấm **Cancel** để thoát, **không** bấm Create. Việc tạo VM là việc của script.
5. Đổi tên rồi chuyển hai file về đúng chỗ:
   - File `ssh-key-....key.pub`: đổi tên thành `ssh_key_from_console.pub`, đặt vào thư mục `oci-free-vm`.
   - File `ssh-key-....key`: đổi tên thành `oracle_vps.key`, đặt vào thư mục `~/.ssh/`.
6. Trên Linux/macOS, giới hạn quyền đọc private key (nếu không, `ssh` sẽ từ chối dùng key):

   ```bash
   chmod 600 ~/.ssh/oracle_vps.key
   ```

### Cách 2: Tự tạo key bằng `ssh-keygen`

```bash
ssh-keygen -t ed25519 -f ~/.ssh/oracle_vps.key -N ""
cp ~/.ssh/oracle_vps.key.pub ssh_key_from_console.pub   # chạy trong thư mục oci-free-vm
```

### Dùng key có sẵn

Nếu bạn đã có key (ví dụ `~/.ssh/id_ed25519.pub`), không cần copy file mà chỉ cần trỏ script tới key đó bằng biến `SSH_KEY_FILE` (xem mục 4).

### SSH vào VM

Khi script chạy xong, SSH vào VM bằng private key:

```bash
ssh -i ~/.ssh/oracle_vps.key ubuntu@<public-ip>
```

File `.gitignore` đã bỏ qua `*.pub`, `*.key` và `*.pem`, nên git sẽ không đưa các file key lên GitHub.

## 4. Chạy

```bash
python create_vm.py
```

Các tuỳ chọn đặt qua biến môi trường (tất cả đều không bắt buộc):

| Biến           | Mặc định                     | Ý nghĩa                                  |
|----------------|------------------------------|------------------------------------------|
| `OCPUS`        | `4`                          | Số OCPU                                  |
| `MEMORY_GB`    | `24`                         | RAM (GB)                                 |
| `VM_NAME`      | `vps-oracle-1996`            | Tên instance                             |
| `INTERVAL`     | `60`                         | Số giây chờ giữa hai lần thử             |
| `SSH_KEY_FILE` | `./ssh_key_from_console.pub` | Đường dẫn tới public key                 |

Ví dụ:

```bash
# Linux / macOS / Git Bash
OCPUS=2 MEMORY_GB=12 python create_vm.py
```

```powershell
# PowerShell
$env:OCPUS=2; $env:MEMORY_GB=12; python create_vm.py
```

Có thể phải chờ vài giờ, thậm chí vài ngày, mới có capacity, nên hãy để script chạy liên tục (dùng `tmux`/`nohup` trên server, hoặc để nguyên cửa sổ terminal). Khi tạo xong, script in ra:

```
RUNNING. SSH: ssh ubuntu@<public-ip>
```

## 5. Chạy trên VPS bằng pm2 + báo Telegram

Trên VPS, code nằm ở `/var/www/oci-free-vm` (cùng chỗ với các dự án khác). pm2 dùng bản cài qua nvm (node v22).

### Telegram

1. Chat với [@BotFather](https://t.me/BotFather), gõ `/newbot` để tạo bot và lấy **token**.
2. Nhắn một tin bất kỳ cho bot, rồi mở `https://api.telegram.org/bot<token>/getUpdates` để lấy `chat.id`.
3. Copy `.env.example` thành `.env` (cạnh `create_vm.py`) và điền vào:

```ini
TELEGRAM_BOT_TOKEN=123456:ABC-your-bot-token
TELEGRAM_CHAT_ID=123456789
```

Nếu thiếu hai biến này, script vẫn chạy nhưng không gửi tin. Có thể đặt thêm `OCPUS`, `MEMORY_GB`, `INTERVAL`, `VM_NAME` trong `.env` (xem mục 4).

Telegram nhận tin khi: script bắt đầu chạy, lần thử đầu tiên rồi khoảng mỗi giờ một lần (mỗi 60 lần thử), tạo được VM (kèm IP), đã có sẵn A1, hết hạn mức Free, hoặc script bị lỗi. Lỗi thiếu `.pem` hoặc config sai chỉ hiện trong `pm2 logs`, không gửi qua Telegram.

### Cài đặt lần đầu (đã làm sẵn trên VPS)

```bash
cd /var/www/oci-free-vm
python3 -m venv .venv && .venv/bin/pip install oci
cp .env.example .env && chmod 600 .env    # rồi điền token
# public key cho VM mới: ssh_key_from_console.pub (xem mục 3)
# /root/.oci/config với key_file=/var/www/oci-free-vm/oci_api_key.pem (xem mục 2)
```

### Chạy

Đặt API key (file `.pem`) ngay trong thư mục dự án, đúng tên `oci_api_key.pem`: `/var/www/oci-free-vm/oci_api_key.pem`. Đường dẫn này khớp với `key_file` trong `/root/.oci/config`. File `.gitignore` đã bỏ qua `*.pem`, nên file này không bị commit. Nếu `.pem` thuộc tài khoản OCI khác thì sửa luôn `user`, `fingerprint` và `tenancy` trong file config đó.

```bash
# từ máy local
scp ~/.oci/oci_api_key.pem VPS:/var/www/oci-free-vm/oci_api_key.pem
ssh VPS 'chmod 600 /var/www/oci-free-vm/oci_api_key.pem'

# trên VPS
cd /var/www/oci-free-vm
pm2 start ecosystem.config.js && pm2 save
pm2 logs oci-free-vm       # xem log
pm2 stop oci-free-vm       # dừng
```

Khi tạo xong VM hoặc đã có sẵn A1, script thoát với mã 0 và pm2 không chạy lại. Nếu script lỗi, pm2 chạy lại sau 60 giây. Nếu lỗi 10 lần liền, mỗi lần chưa chạy được quá 5 phút (ví dụ thiếu `.pem`), pm2 dừng hẳn. Sửa lỗi xong thì `pm2 restart oci-free-vm`.

### Cập nhật code lên VPS

```bash
scp create_vm.py ecosystem.config.js VPS:/var/www/oci-free-vm/
ssh VPS 'pm2 restart oci-free-vm'   # nếu đang chạy
```

## Lưu ý

- Gói Always Free chỉ cho tổng cộng **200 GB** dung lượng ổ đĩa (block storage, tính cả boot volume và backup). Boot volume 200 GB của VM này đã dùng hết hạn mức. Nếu tài khoản đang có ổ đĩa hoặc bản backup khác thì sẽ vượt hạn mức: tài khoản PAYG có thể bị tính phí, còn tài khoản Free có thể không tạo được VM. Muốn đổi dung lượng thì sửa `BOOT_GB` trong `create_vm.py`.
- Nếu bị lỗi `429 TooManyRequests`, script tự tăng thời gian chờ (tối đa 600 giây).
- Nếu gặp `LimitExceeded`, tức là đã dùng hết hạn mức Free, script sẽ dừng.
- Lỗi `401` hay xuất hiện ngắt quãng ngay sau khi nâng tài khoản lên PAYG; script tự thử lại sau 60 giây.
- Bấm `Ctrl+C` để dừng.
