# Prism · v0.3.0

## 第一次使用

1. 引用图片发送 /steg rgb、/steg planes red 或 /histogram。QQ 可能重编码图片，要保留字节应发原始文件。
2. 发送 /misc upload，60 秒内发送一张无文字图片或上传群文件。也可直接引用图片发送该命令。成功后得到 8 位编号，例如 A1B2C3D4。
3. 使用 /fileinfo A1B2C3D4、/hexview A1B2C3D4 0x10 64、/steg A1B2C3D4 plane blue 0。/misc list 查看编号，/misc clear 清空本会话个人文件并取消等待。

引用图片时省略编号；无引用时编号放在命令后、参数前。/imgdiff 使用两个编号或同一消息中的两张图片。编号仅原发送者在同一机器人、同一群或原私聊可用。群内发送的原图和结果仍对群成员可见。不要上传含凭据、个人信息或未经授权的文件。脱敏只覆盖部分常见模式。

## 命令速查

|分类|命令和参数|
|---|---|
|古典密码正向教学|/caesar 3 Hello、/vigenere LEMON HELLO、/railfence 3 HELLO、/affine 5 8 HELLO、/playfair KEY HELLO、/atbash、/bacon、/polybius。不可用于保护真实数据。|
|编码|/base58、/base62、/base85、/ascii85、/base32hex、/morse 均接 encode 或 decode 和文本；/charset encode gbk 中文、/endian 01 02、/bytes 你好。可引用文本。|
|文件|/fileinfo 签名与摘要、/hexview [偏移] [长度] 默认 0、128，最多 256 字节，支持十六进制；/strings、/structure、/zipinfo 可接 1–10 页码。ZIP 仅读目录，不解压、不支持多卷或 ZIP64。|
|结构|/pnginfo、/jpginfo、/gifinfo、/wavinfo、/pdfinfo。文件签名只是初步识别，PDF 页数为前 1 MiB 内的估计。|
|图像|/steg info、rgb、red、green、blue、alpha、planes red、plane blue 0（位号 0–7）、gray、invert、threshold 128、contrast、brightness、edge、equalize、palette；/histogram、/exif、/cleanmeta、/imgdiff。仅处理首帧，清理后输出 PNG。|
|条码|/barcode 本地识别并显示脱敏摘要，不跟随链接；/qrprep gray、invert 或 threshold 128。|
|音频|/audio info、/audio waveform、/audio spectrum。仅 PCM WAV，单声道或双声道，8/16/24/32 位，最多 60 秒、300 万帧，频谱为相对强度图。|

## 部署限制

- 图片支持 OneBot 消息中的内嵌 Base64 或允许列表内的 QQ HTTPS CDN；群文件依赖 group_upload 通知及 get_group_file_url 扩展。仅提供本地路径、HTTP 地址、重定向或其他域名的协议端不支持下载。私聊普通文件通知暂不支持。
- 关闭网络后不下载附件；安全模式暂停上传和文件分析。/禁用分类 crypto、misc、steg 可按群控制。禁用 misc 后 steg 仍可独立分析引用图片；关闭全部文件处理请配置 misc.enabled=false。
- [配置样例](../config.example.toml) 的 [misc] 默认单文件 10 MiB、每用户 3 份、全进程 100 MiB、有效期 300 秒，过期即拒绝访问，每 5 秒清理。重启清空；多进程不共享。图片在解码前校验 PNG、JPEG、GIF、WebP、BMP 魔数及头部尺寸，单帧最多 1200 万像素、单边最多 32768；动画最多 30 帧且画布像素数 × 帧数最多 3600 万。条码与二维码预处理仅接受静态 PNG/JPEG/WebP，单边最多 16384。图片比较先检查两份输入再解码。普通文件签名查看不展开图片。
- 并发默认 2，单任务 10 秒，超时终止解析进程。Linux 额外限制解析进程地址空间为 768 MiB。独立进程并非完整系统沙箱，建议非 root 运行并设置容器资源限制。协议端缓存和群消息留存由部署者另行管理。
