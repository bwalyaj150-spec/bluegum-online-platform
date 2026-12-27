import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:livekit_client/livekit_client.dart' as lk;
import 'package:file_picker/file_picker.dart';
import 'package:flutter/services.dart';
import 'package:url_launcher/url_launcher.dart';
import 'trust_certs.dart';

const String kLiveKitUrl = 'wss://educational-platform-9f8clzva.livekit.cloud';

/// Backend endpoint that creates a brand new student account.
/// Change this if your backend uses a different path.
const String kRegisterStudentPath = '/students/register';

String get kApiBase {
  return 'https://bluegum-api.onrender.com';
}

void main() {
  installBundledCertificates();
  runApp(const EducationalApp());
}

class EducationalApp extends StatelessWidget {
  const EducationalApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'BLUEGUM ONLINE PLATFORM',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: Colors.blue),
        useMaterial3: true,
      ),
      home: const LoginScreen(),
    );
  }
}

// --- LOGO ---
class BluegumLogo extends StatelessWidget {
  final double size;
  const BluegumLogo({super.key, this.size = 100});

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: size,
      height: size,
      child: CustomPaint(painter: _BluegumLogoPainter()),
    );
  }
}

class _BluegumLogoPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    canvas.scale(size.width / 512, size.height / 512);
    const full = Rect.fromLTWH(0, 0, 512, 512);
    final bgPaint = Paint()
      ..shader = const LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [Color(0xFF42A5F5), Color(0xFF1565C0)],
      ).createShader(full);
    canvas.drawRRect(RRect.fromRectAndRadius(full, const Radius.circular(112)), bgPaint);
    canvas.save();
    canvas.translate(256, 276);
    canvas.rotate(12 * math.pi / 180);
    canvas.translate(-256, -276);
    final leafPath = Path()
      ..moveTo(256, 276)
      ..cubicTo(196, 226, 196, 146, 256, 84)
      ..cubicTo(316, 146, 316, 226, 256, 276)
      ..close();
    final leafPaint = Paint()
      ..shader = const LinearGradient(
        begin: Alignment.topCenter,
        end: Alignment.bottomCenter,
        colors: [Color(0xFFB9F6CA), Color(0xFF4DD0E1)],
      ).createShader(const Rect.fromLTWH(196, 84, 120, 192));
    canvas.drawPath(leafPath, leafPaint);
    final ribPaint = Paint()
      ..color = const Color(0x8C1976D2)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 6
      ..strokeCap = StrokeCap.round;
    canvas.drawLine(const Offset(256, 268), const Offset(256, 120), ribPaint);
    canvas.restore();
    final basePath = Path()
      ..moveTo(256, 412)
      ..cubicTo(216, 378, 146, 370, 90, 386)
      ..lineTo(90, 372)
      ..cubicTo(146, 356, 216, 364, 256, 398)
      ..cubicTo(296, 364, 366, 356, 422, 372)
      ..lineTo(422, 386)
      ..cubicTo(366, 370, 296, 378, 256, 412)
      ..close();
    canvas.drawPath(basePath, Paint()..color = const Color(0xFF90CAF9));
    final leftPage = Path()
      ..moveTo(256, 398)
      ..cubicTo(220, 364, 150, 356, 100, 370)
      ..lineTo(100, 254)
      ..cubicTo(150, 240, 220, 248, 256, 280)
      ..close();
    canvas.drawPath(leftPage, Paint()..color = Colors.white);
    final rightPage = Path()
      ..moveTo(256, 398)
      ..cubicTo(292, 364, 362, 356, 412, 370)
      ..lineTo(412, 254)
      ..cubicTo(362, 240, 292, 248, 256, 280)
      ..close();
    canvas.drawPath(rightPage, Paint()..color = const Color(0xFFE3F2FD));
    final spinePaint = Paint()
      ..color = const Color(0x591976D2)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 5
      ..strokeCap = StrokeCap.round;
    canvas.drawLine(const Offset(256, 280), const Offset(256, 398), spinePaint);
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}

// --- LOGOUT HELPER ---
Future<void> confirmAndLogout(BuildContext context) async {
  final bool? confirmed = await showDialog<bool>(
    context: context,
    builder: (dialogCtx) => AlertDialog(
      title: const Text('Log out'),
      content: const Text('Are you sure you want to log out?'),
      actions: [
        TextButton(
            onPressed: () => Navigator.pop(dialogCtx, false), child: const Text('Cancel')),
        ElevatedButton(
            onPressed: () => Navigator.pop(dialogCtx, true), child: const Text('Log out')),
      ],
    ),
  );
  if (confirmed == true && context.mounted) {
    Navigator.pushAndRemoveUntil(
      context,
      MaterialPageRoute(builder: (context) => const LoginScreen()),
      (route) => false,
    );
  }
}

// --- NETWORK ERROR HELPER ---
String describeNetworkError(Object e) {
  if (e is TimeoutException) {
    return 'The server is taking too long to answer. It may be waking up. '
        'Please wait a minute and try again.';
  }
  if (e is FormatException) {
    return 'The server sent an unexpected reply. Please wait a minute and try again.';
  }
  return 'Could not reach the server. Check your internet connection and try again.\n'
      '(${e.runtimeType}: $e)';
}

// --- LOGIN ---
class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _identifierController = TextEditingController();
  final _passwordController = TextEditingController();
  bool _isLoading = false;

  @override
  void dispose() {
    _identifierController.dispose();
    _passwordController.dispose();
    super.dispose();
  }

  Future<void> _login() async {
    setState(() => _isLoading = true);
    final identifier = _identifierController.text.trim();
    final password = _passwordController.text.trim();
    final isEmail = identifier.contains('@');
    final endpoint = isEmail ? '/login' : '/login/student';
    final url = Uri.parse('$kApiBase$endpoint');

    void showMessage(String message) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(message), duration: const Duration(seconds: 8)),
      );
    }

    try {
      // A sleeping free server can take about a minute to wake up, so wait up to 90 seconds.
      final response = await http
          .post(
            url,
            headers: {"Content-Type": "application/json"},
            body: jsonEncode(isEmail
                ? {"email": identifier, "password": password}
                : {"student_number": identifier, "password": password}),
          )
          .timeout(const Duration(seconds: 90));

      if (response.statusCode == 200) {
        final data = jsonDecode(response.body);
        if (mounted) {
          Navigator.pushReplacement(
            context,
            MaterialPageRoute(
              builder: (context) => data['role'] == 'teacher'
                  ? TeacherDashboard(token: data['access_token'])
                  : StudentDashboard(token: data['access_token']),
            ),
          );
        }
      } else {
        String message;
        try {
          final body = jsonDecode(response.body);
          message = (body is Map && body['detail'] != null)
              ? '${body['detail']}'
              : 'Login failed (code ${response.statusCode}).';
        } catch (_) {
          message = 'The server is starting up or busy (code ${response.statusCode}). '
              'Please wait a minute and try again.';
        }
        showMessage(message);
      }
    } catch (e) {
      showMessage(describeNetworkError(e));
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }
  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24.0),
          child: Column(
            children: [
              const BluegumLogo(size: 100),
              const SizedBox(height: 20),
              const Text('BLUEGUM ONLINE PLATFORM',
                  style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold)),
              const SizedBox(height: 40),
              TextField(
                  controller: _identifierController,
                  decoration: const InputDecoration(
                      labelText: 'Email or Student Number',
                      border: OutlineInputBorder(),
                      prefixIcon: Icon(Icons.person))),
              const SizedBox(height: 16),
              TextField(
                  controller: _passwordController,
                  obscureText: true,
                  decoration: const InputDecoration(
                      labelText: 'Password',
                      border: OutlineInputBorder(),
                      prefixIcon: Icon(Icons.lock))),
              const SizedBox(height: 24),
              ElevatedButton(
                onPressed: _isLoading ? null : _login,
                style: ElevatedButton.styleFrom(
                    padding: const EdgeInsets.symmetric(vertical: 16),
                    backgroundColor: Colors.blue,
                    foregroundColor: Colors.white),
                child: _isLoading
                    ? const CircularProgressIndicator(color: Colors.white)
                    : const Text('LOGIN', style: TextStyle(fontWeight: FontWeight.bold)),
              ),
              const SizedBox(height: 12),
              TextButton(
                onPressed: () => Navigator.push(context,
                    MaterialPageRoute(builder: (context) => const TeacherSignupScreen())),
                child: const Text('New teacher? Register here'),
              ),
              if (_isLoading)
                const Padding(
                  padding: EdgeInsets.only(top: 12),
                  child: Text(
                    'Connecting to the server... the first login can take up to a minute.',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: Colors.black54),
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

// --- NEW TEACHER SIGN-UP ---
class TeacherSignupScreen extends StatefulWidget {
  const TeacherSignupScreen({super.key});
  @override
  State<TeacherSignupScreen> createState() => _TeacherSignupScreenState();
}

class _TeacherSignupScreenState extends State<TeacherSignupScreen> {
  final _name = TextEditingController();
  final _email = TextEditingController();
  final _phone = TextEditingController();
  final _nrc = TextEditingController();
  final _school = TextEditingController();
  final _tcz = TextEditingController();
  final _password = TextEditingController();
  final _confirm = TextEditingController();
  bool _isLoading = false;

  @override
  void dispose() {
    for (final c in [_name, _email, _phone, _nrc, _school, _tcz, _password, _confirm]) {
      c.dispose();
    }
    super.dispose();
  }

  void _snack(String message) {
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
    }
  }

  Future<void> _submit() async {
    if ([_name, _email, _phone, _nrc, _school, _tcz, _password]
        .any((c) => c.text.trim().isEmpty)) {
      _snack('Please fill in all the fields.');
      return;
    }
    if (!_email.text.contains('@')) {
      _snack('Enter a valid email address.');
      return;
    }
    if (_password.text.length < 6) {
      _snack('Password must be at least 6 characters.');
      return;
    }
    if (_password.text != _confirm.text) {
      _snack('Passwords do not match.');
      return;
    }

    setState(() => _isLoading = true);
    try {
      final response = await http.post(
        Uri.parse('$kApiBase/register/teacher'),
        headers: {"Content-Type": "application/json"},
        body: jsonEncode({
          "full_name": _name.text.trim(),
          "email": _email.text.trim(),
          "phone_number": _phone.text.trim(),
          "nrc_number": _nrc.text.trim(),
          "school_name": _school.text.trim(),
          "teaching_certificate_number": _tcz.text.trim(),
          "password": _password.text,
        }),
      );
      if (response.statusCode == 200 || response.statusCode == 201) {
        if (!mounted) return;
        // Log the new teacher in automatically with the details just entered
        try {
          final loginResponse = await http.post(
            Uri.parse('$kApiBase/login'),
            headers: {"Content-Type": "application/json"},
            body: jsonEncode({"email": _email.text.trim(), "password": _password.text}),
          );
          if (!mounted) return;
          if (loginResponse.statusCode == 200) {
            final loginData = jsonDecode(loginResponse.body);
            Navigator.pushAndRemoveUntil(
              context,
              MaterialPageRoute(
                  builder: (context) => TeacherDashboard(token: loginData['access_token'])),
              (route) => false,
            );
            return;
          }
        } catch (_) {}
        if (!mounted) return;
        _snack('Registration successful. Please log in.');
        Navigator.pop(context);
      } else {
        String detail = 'Registration failed (${response.statusCode}).';
        try {
          final body = jsonDecode(response.body);
          if (body is Map && body['detail'] is String) detail = body['detail'];
        } catch (_) {}
        _snack(detail);
      }
    } catch (e) {
      _snack('Connection error.');
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  Widget _field(TextEditingController c, String label, IconData icon,
      {bool obscure = false, TextInputType? type}) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 16),
      child: TextField(
        controller: c,
        obscureText: obscure,
        keyboardType: type,
        decoration: InputDecoration(
            labelText: label, border: const OutlineInputBorder(), prefixIcon: Icon(icon)),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: const Text('Teacher Registration'),
          backgroundColor: Colors.blue,
          foregroundColor: Colors.white),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          children: [
            _field(_name, 'Full Name', Icons.person),
            _field(_email, 'Email', Icons.email, type: TextInputType.emailAddress),
            _field(_phone, 'Phone Number', Icons.phone, type: TextInputType.phone),
            _field(_nrc, 'NRC Number', Icons.badge),
            _field(_school, 'School Where You Teach', Icons.school),
            _field(_tcz, 'TCZ Number', Icons.verified_user),
            _field(_password, 'Password', Icons.lock, obscure: true),
            _field(_confirm, 'Confirm Password', Icons.lock_outline, obscure: true),
            const SizedBox(height: 8),
            ElevatedButton(
              onPressed: _isLoading ? null : _submit,
              style: ElevatedButton.styleFrom(
                  backgroundColor: Colors.blue,
                  foregroundColor: Colors.white,
                  minimumSize: const Size.fromHeight(50)),
              child: _isLoading
                  ? const CircularProgressIndicator(color: Colors.white)
                  : const Text('REGISTER',
                      style: TextStyle(fontWeight: FontWeight.bold)),
            ),
          ],
        ),
      ),
    );
  }
}

// --- TEACHER DASHBOARD ---
class TeacherDashboard extends StatelessWidget {
  final String token;
  const TeacherDashboard({super.key, required this.token});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: const Text('Teacher Dashboard'),
          backgroundColor: Colors.blue,
          foregroundColor: Colors.white,
          actions: [
            IconButton(
              icon: const Icon(Icons.logout),
              tooltip: 'Log out',
              onPressed: () => confirmAndLogout(context),
            ),
          ]),
      body: Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const Icon(Icons.dashboard, size: 80, color: Colors.blue),
            const SizedBox(height: 20),
            const Text('Welcome, Teacher!',
                style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold)),
            const SizedBox(height: 40),
            ElevatedButton.icon(
                onPressed: () => Navigator.push(context,
                    MaterialPageRoute(builder: (context) => CreateClassScreen(token: token))),
                icon: const Icon(Icons.add),
                label: const Text('Create New Class')),
            const SizedBox(height: 20),
            ElevatedButton.icon(
                onPressed: () => Navigator.push(
                    context,
                    MaterialPageRoute(
                        builder: (context) => RegisterStudentScreen(token: token))),
                style: ElevatedButton.styleFrom(
                    backgroundColor: Colors.green, foregroundColor: Colors.white),
                icon: const Icon(Icons.person_add_alt_1),
                label: const Text('Register New Student')),
            const SizedBox(height: 20),
            ElevatedButton.icon(
                onPressed: () => Navigator.push(context,
                    MaterialPageRoute(builder: (context) => MyClassesScreen(token: token))),
                icon: const Icon(Icons.list),
                label: const Text('View My Classes')),
          ],
        ),
      ),
    );
  }
}

// --- REGISTER NEW STUDENT ---
class RegisterStudentScreen extends StatefulWidget {
  final String token;
  const RegisterStudentScreen({super.key, required this.token});
  @override
  State<RegisterStudentScreen> createState() => _RegisterStudentScreenState();
}

class _RegisterStudentScreenState extends State<RegisterStudentScreen> {
  final _nameController = TextEditingController();
  final _phoneController = TextEditingController();
  String? _gender;
  bool _isLoading = false;

  @override
  void dispose() {
    _nameController.dispose();
    _phoneController.dispose();
    super.dispose();
  }

  void _snack(String message) {
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
    }
  }

  Future<void> _register() async {
    final name = _nameController.text.trim();
    final phone = _phoneController.text.trim();
    if (name.isEmpty || _gender == null || phone.isEmpty) {
      _snack('Please enter the name, gender and phone number.');
      return;
    }

    setState(() => _isLoading = true);
    try {
      final response = await http.post(
        Uri.parse('$kApiBase$kRegisterStudentPath'),
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer ${widget.token}"
        },
        body: jsonEncode({"full_name": name, "gender": _gender, "phone": phone}),
      );

      if (response.statusCode == 200 || response.statusCode == 201) {
        final data = jsonDecode(response.body);
        final studentNumber = '${data['student_number'] ?? ''}';
        final tempPassword =
            '${data['temporary_password'] ?? data['temp_password'] ?? data['password'] ?? ''}';
        if (!mounted) return;
        _nameController.clear();
        _phoneController.clear();
        setState(() => _gender = null);
        _showCredentials(name, studentNumber, tempPassword);
      } else {
        String detail = 'Could not register student (${response.statusCode}).';
        try {
          final body = jsonDecode(response.body);
          if (body is Map && body['detail'] != null) detail = '${body['detail']}';
        } catch (_) {}
        _snack(detail);
      }
    } catch (e) {
      _snack('Connection error.');
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  void _showCredentials(String name, String studentNumber, String tempPassword) {
    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (dialogCtx) => AlertDialog(
        title: const Text('✅ Student Registered'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(name, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
            const SizedBox(height: 16),
            const Text('Student Number (permanent):'),
            Row(
              children: [
                Expanded(
                  child: SelectableText(studentNumber,
                      style: const TextStyle(
                          fontSize: 20, fontWeight: FontWeight.bold, color: Colors.blue)),
                ),
                IconButton(
                  icon: const Icon(Icons.copy),
                  onPressed: () => Clipboard.setData(ClipboardData(text: studentNumber)),
                ),
              ],
            ),
            const SizedBox(height: 8),
            const Text('Temporary Password:'),
            Row(
              children: [
                Expanded(
                  child: SelectableText(tempPassword,
                      style: const TextStyle(
                          fontSize: 20, fontWeight: FontWeight.bold, color: Colors.red)),
                ),
                IconButton(
                  icon: const Icon(Icons.copy),
                  onPressed: () => Clipboard.setData(ClipboardData(text: tempPassword)),
                ),
              ],
            ),
            const SizedBox(height: 12),
            const Text('Write these down and give them to the student.',
                style: TextStyle(fontStyle: FontStyle.italic)),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialogCtx), child: const Text('DONE')),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: const Text('Register New Student'),
          backgroundColor: Colors.green,
          foregroundColor: Colors.white),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          children: [
            TextField(
                controller: _nameController,
                textCapitalization: TextCapitalization.words,
                decoration: const InputDecoration(
                    labelText: 'Full Name',
                    border: OutlineInputBorder(),
                    prefixIcon: Icon(Icons.person))),
            const SizedBox(height: 16),
            DropdownButtonFormField<String>(
              initialValue: _gender,
              decoration: const InputDecoration(
                  labelText: 'Gender',
                  border: OutlineInputBorder(),
                  prefixIcon: Icon(Icons.wc)),
              items: const [
                DropdownMenuItem(value: 'Male', child: Text('Male')),
                DropdownMenuItem(value: 'Female', child: Text('Female')),
              ],
              onChanged: (v) => setState(() => _gender = v),
            ),
            const SizedBox(height: 16),
            TextField(
                controller: _phoneController,
                keyboardType: TextInputType.phone,
                decoration: const InputDecoration(
                    labelText: 'Phone Number',
                    border: OutlineInputBorder(),
                    prefixIcon: Icon(Icons.phone))),
            const SizedBox(height: 24),
            ElevatedButton(
              onPressed: _isLoading ? null : _register,
              style: ElevatedButton.styleFrom(
                  padding: const EdgeInsets.symmetric(vertical: 16),
                  backgroundColor: Colors.green,
                  foregroundColor: Colors.white,
                  minimumSize: const Size.fromHeight(50)),
              child: _isLoading
                  ? const CircularProgressIndicator(color: Colors.white)
                  : const Text('REGISTER STUDENT',
                      style: TextStyle(fontWeight: FontWeight.bold)),
            ),
          ],
        ),
      ),
    );
  }
}

// --- CREATE CLASS ---
class CreateClassScreen extends StatefulWidget {
  final String token;
  const CreateClassScreen({super.key, required this.token});
  @override
  State<CreateClassScreen> createState() => _CreateClassScreenState();
}

class _CreateClassScreenState extends State<CreateClassScreen> {
  final _name = TextEditingController();
  final _subject = TextEditingController();
  final _grade = TextEditingController();
  bool _isLoading = false;

  @override
  void dispose() {
    _name.dispose();
    _subject.dispose();
    _grade.dispose();
    super.dispose();
  }

  Future<void> _createClass() async {
    setState(() => _isLoading = true);
    try {
      final response = await http.post(
        Uri.parse('$kApiBase/classes/create'),
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer ${widget.token}"
        },
        body: jsonEncode({
          "name": _name.text.trim(),
          "subject": _subject.text.trim(),
          "grade": _grade.text.trim()
        }),
      );
      if (response.statusCode == 200) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(SnackBar(
              content: Text('Class Created! Code: ${jsonDecode(response.body)['class_code']}')));
          Navigator.pop(context);
        }
      } else {
        if (mounted) {
          ScaffoldMessenger.of(context)
              .showSnackBar(const SnackBar(content: Text('Could not create class.')));
        }
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('Connection error.')));
      }
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: const Text('Create New Class'),
          backgroundColor: Colors.blue,
          foregroundColor: Colors.white),
      body: Padding(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          children: [
            TextField(
                controller: _name,
                decoration: const InputDecoration(
                    labelText: 'Class Name', border: OutlineInputBorder())),
            const SizedBox(height: 16),
            TextField(
                controller: _subject,
                decoration: const InputDecoration(
                    labelText: 'Subject', border: OutlineInputBorder())),
            const SizedBox(height: 16),
            TextField(
                controller: _grade,
                decoration: const InputDecoration(
                    labelText: 'Grade', border: OutlineInputBorder())),
            const SizedBox(height: 24),
            ElevatedButton(
              onPressed: _isLoading ? null : _createClass,
              style: ElevatedButton.styleFrom(
                  padding: const EdgeInsets.symmetric(vertical: 16),
                  backgroundColor: Colors.blue,
                  foregroundColor: Colors.white),
              child: _isLoading
                  ? const CircularProgressIndicator(color: Colors.white)
                  : const Text('CREATE CLASS'),
            ),
          ],
        ),
      ),
    );
  }
}

// --- TEACHER CLASS LIST ---
class MyClassesScreen extends StatefulWidget {
  final String token;
  const MyClassesScreen({super.key, required this.token});
  @override
  State<MyClassesScreen> createState() => _MyClassesScreenState();
}

class _MyClassesScreenState extends State<MyClassesScreen> {
  List<dynamic> _classes = [];
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _fetchClasses();
  }

  Future<void> _fetchClasses() async {
    try {
      final response = await http.get(Uri.parse('$kApiBase/teacher/my-classes'),
          headers: {"Authorization": "Bearer ${widget.token}"});
      if (!mounted) return;
      if (response.statusCode == 200) {
        setState(() {
          _classes = jsonDecode(response.body)['classes'];
          _isLoading = false;
        });
      } else {
        setState(() => _isLoading = false);
      }
    } catch (e) {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: const Text('My Classes'),
          backgroundColor: Colors.blue,
          foregroundColor: Colors.white),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : _classes.isEmpty
              ? const Center(child: Text('No classes found.'))
              : ListView.builder(
                  padding: const EdgeInsets.all(16),
                  itemCount: _classes.length,
                  itemBuilder: (context, index) {
                    final cls = _classes[index];
                    return Card(
                      margin: const EdgeInsets.only(bottom: 12),
                      child: ListTile(
                        leading: const Icon(Icons.class_, color: Colors.blue, size: 40),
                        title: Text(cls['name'],
                            style: const TextStyle(fontWeight: FontWeight.bold)),
                        subtitle: Text('Subject: ${cls['subject']} | Code: ${cls['class_code']}'),
                        onTap: () => Navigator.push(
                            context,
                            MaterialPageRoute(
                                builder: (context) => TeacherClassDetailsScreen(
                                    token: widget.token,
                                    classId: cls['id'],
                                    className: cls['name'],
                                    classCode: cls['class_code']))),
                      ),
                    );
                  },
                ),
    );
  }
}

// --- TEACHER CLASS DETAILS ---
class TeacherClassDetailsScreen extends StatefulWidget {
  final String token;
  final int classId;
  final String className;
  final String classCode;

  const TeacherClassDetailsScreen(
      {super.key,
      required this.token,
      required this.classId,
      required this.className,
      required this.classCode});
  @override
  State<TeacherClassDetailsScreen> createState() => _TeacherClassDetailsScreenState();
}

class _TeacherClassDetailsScreenState extends State<TeacherClassDetailsScreen> {
  List<dynamic> _students = [];
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _fetchRegister();
  }

  Future<void> _fetchRegister() async {
    try {
      final response = await http.get(
          Uri.parse('$kApiBase/classes/${widget.classId}/register'),
          headers: {"Authorization": "Bearer ${widget.token}"});
      if (!mounted) return;
      if (response.statusCode == 200) {
        setState(() {
          _students = jsonDecode(response.body)['students'];
          _isLoading = false;
        });
      } else {
        setState(() => _isLoading = false);
      }
    } catch (e) {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  Future<void> _joinTeacherRoom(String liveCode, String? slideFile) async {
    try {
      final tokenResponse = await http.post(
        Uri.parse('$kApiBase/live/join-room'),
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer ${widget.token}"
        },
        body: jsonEncode({"live_code": liveCode}),
      );
      if (!mounted) return;
      if (tokenResponse.statusCode == 200) {
        final tokenData = jsonDecode(tokenResponse.body);
        Navigator.push(
          context,
          MaterialPageRoute(
            builder: (context) => LiveAudioRoom(
              token: tokenData['token'],
              roomName: tokenData['room_name'],
              identity: tokenData['identity'],
              isTeacher: true,
              classId: widget.classId,
              apiToken: widget.token,
              initialSlideFile: slideFile,
            ),
          ),
        );
      } else {
        ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text('Could not join room (${tokenResponse.statusCode}).')));
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('Connection error')));
      }
    }
  }

  Future<void> _startLiveClass() async {
    final topicController = TextEditingController();
    PlatformFile? pickedPdf;

    final bool? start = await showDialog<bool>(
      context: context,
      builder: (dialogCtx) => StatefulBuilder(
        builder: (dialogCtx, setDialogState) => AlertDialog(
          title: const Text('Start Live Class'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              TextField(
                  controller: topicController,
                  decoration: const InputDecoration(labelText: 'Enter Topic')),
              const SizedBox(height: 16),
              OutlinedButton.icon(
                onPressed: () async {
                  final List<PlatformFile> files = await FilePicker.pickFiles(
                    type: FileType.custom,
                    allowedExtensions: ['pdf'],
                  );
                  if (files.isNotEmpty) {
                    setDialogState(() => pickedPdf = files.first);
                  }
                },
                icon: const Icon(Icons.slideshow),
                label: const Text('Attach PDF slides (optional)'),
              ),
              if (pickedPdf != null)
                Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: Text(pickedPdf!.name, overflow: TextOverflow.ellipsis),
                ),
            ],
          ),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(dialogCtx, false),
                child: const Text('Cancel')),
            ElevatedButton(
                onPressed: () => Navigator.pop(dialogCtx, true),
                child: const Text('Start')),
          ],
        ),
      ),
    );

    final topicTitle = topicController.text.trim();
    if (start != true || topicTitle.isEmpty) return;

    try {
      final request = http.MultipartRequest(
          'POST', Uri.parse('$kApiBase/classes/${widget.classId}/topics'));
      request.headers['Authorization'] = 'Bearer ${widget.token}';
      request.fields['title'] = topicTitle;
      request.fields['notes_content'] = 'Live session notes';
      if (pickedPdf != null) {
        final pdfBytes = await pickedPdf!.readAsBytes();
        request.files.add(
            http.MultipartFile.fromBytes('file', pdfBytes, filename: pickedPdf!.name));
      }
      final streamedResponse = await request.send();
      final topicResponse = await http.Response.fromStream(streamedResponse);

      if (topicResponse.statusCode != 200) {
        if (mounted) {
          ScaffoldMessenger.of(context)
              .showSnackBar(const SnackBar(content: Text('Failed to create topic')));
        }
        return;
      }

      final topicData = jsonDecode(topicResponse.body);
      final int topicId = topicData['id'];

      // The saved PDF's file name (used to show the slides in the live room)
      String? slideFile;
      final savedPath = topicData['file_path'];
      if (savedPath is String && savedPath.isNotEmpty) {
        slideFile = savedPath.replaceAll('\\', '/').split('/').last;
      }

      final liveResponse = await http.post(
        Uri.parse('$kApiBase/classes/${widget.classId}/start-live'),
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer ${widget.token}"
        },
        body: jsonEncode({"topic_id": topicId}),
      );
      if (liveResponse.statusCode == 200) {
        final liveCode = jsonDecode(liveResponse.body)['live_code'].toString();
        if (!mounted) return;
        showDialog(
          context: context,
          barrierDismissible: false,
          builder: (dialogCtx) => AlertDialog(
            title: const Text('🔴 LIVE NOW'),
            content: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Text('Share this Live Code:'),
                const SizedBox(height: 20),
                SelectableText(liveCode,
                    style: const TextStyle(
                        fontSize: 32, fontWeight: FontWeight.bold, color: Colors.red)),
              ],
            ),
            actions: [
              TextButton(
                onPressed: () {
                  Navigator.pop(dialogCtx);
                  _joinTeacherRoom(liveCode, slideFile);
                },
                child: const Text('JOIN AUDIO ROOM'),
              ),
            ],
          ),
        );
      } else {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
              SnackBar(content: Text('Could not start live class (${liveResponse.statusCode}).')));
        }
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('Connection error')));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.className),
        backgroundColor: Colors.blue,
        foregroundColor: Colors.white,
        actions: [
          IconButton(
            icon: const Icon(Icons.person_add),
            onPressed: () {
              final c = TextEditingController();
              showDialog(
                context: context,
                builder: (dialogCtx) => AlertDialog(
                  title: const Text('Add Student'),
                  content: TextField(
                      controller: c,
                      decoration: const InputDecoration(labelText: 'Student Number')),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(dialogCtx),
                        child: const Text('Cancel')),
                    TextButton(
                      onPressed: () async {
                        final studentNumber = c.text.trim();
                        Navigator.pop(dialogCtx);
                        try {
                          final res = await http.post(
                            Uri.parse(
                                '$kApiBase/classes/${widget.classId}/add-existing-student'),
                            headers: {
                              "Content-Type": "application/json",
                              "Authorization": "Bearer ${widget.token}"
                            },
                            body: jsonEncode({"student_number": studentNumber}),
                          );
                          if (res.statusCode == 200) {
                            _fetchRegister();
                            if (mounted) {
                              final added = jsonDecode(res.body);
                              ScaffoldMessenger.of(context).showSnackBar(SnackBar(
                                  content: Text('${added['full_name']} added to the class.')));
                            }
                          } else if (mounted) {
                            String detail = 'Could not add student (${res.statusCode}).';
                            try {
                              final body = jsonDecode(res.body);
                              if (body is Map && body['detail'] is String) detail = body['detail'];
                            } catch (_) {}
                            ScaffoldMessenger.of(context)
                                .showSnackBar(SnackBar(content: Text(detail)));
                          }
                        } catch (e) {
                          if (mounted) {
                            ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(content: Text('Connection error')));
                          }
                        }
                      },
                      child: const Text('Add'),
                    ),
                  ],
                ),
              );
            },
          ),
          IconButton(
            icon: const Icon(Icons.upload_file),
            onPressed: () => Navigator.push(
                context,
                MaterialPageRoute(
                    builder: (context) => UploadNotesScreen(
                        token: widget.token,
                        classId: widget.classId,
                        className: widget.className))),
          ),
        ],
      ),
      body: Column(
        children: [
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(20),
            color: Colors.blue.shade50,
            child: Column(
              children: [
                const Text('Class Code',
                    style: TextStyle(color: Colors.blue, fontWeight: FontWeight.bold)),
                Text(widget.classCode,
                    style: const TextStyle(fontSize: 28, fontWeight: FontWeight.bold)),
              ],
            ),
          ),
          const Padding(
              padding: EdgeInsets.all(16.0),
              child: Text('Student Register',
                  style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold))),
          Expanded(
            child: _isLoading
                ? const Center(child: CircularProgressIndicator())
                : _students.isEmpty
                    ? const Center(child: Text('No students enrolled yet.'))
                    : ListView.builder(
                        itemCount: _students.length,
                        itemBuilder: (context, index) {
                          final student = _students[index];
                          final name = '${student['full_name']}';
                          return ListTile(
                            leading: CircleAvatar(
                                child: Text(name.isEmpty ? '?' : name[0].toUpperCase())),
                            title: Text(name),
                            subtitle: Text('${student['student_number']}'),
                          );
                        },
                      ),
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _startLiveClass,
        backgroundColor: Colors.red,
        icon: const Icon(Icons.mic, color: Colors.white),
        label: const Text('START LIVE CLASS', style: TextStyle(color: Colors.white)),
      ),
    );
  }
}

// --- UPLOAD NOTES ---
class UploadNotesScreen extends StatefulWidget {
  final String token;
  final int classId;
  final String className;
  const UploadNotesScreen(
      {super.key, required this.token, required this.classId, required this.className});

  @override
  State<UploadNotesScreen> createState() => _UploadNotesScreenState();
}

class _UploadNotesScreenState extends State<UploadNotesScreen> {
  final _titleController = TextEditingController();
  final _notesController = TextEditingController();
  PlatformFile? _pickedFile;
  bool _isLoading = false;

  @override
  void dispose() {
    _titleController.dispose();
    _notesController.dispose();
    super.dispose();
  }

  Future<void> _pickFile() async {
    final List<PlatformFile> files = await FilePicker.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['pdf', 'doc', 'docx'],
    );
    if (files.isNotEmpty) {
      setState(() => _pickedFile = files.first);
    }
  }

  Future<void> _uploadNotes() async {
    if (_titleController.text.isEmpty) return;
    setState(() => _isLoading = true);

    final request = http.MultipartRequest(
      'POST',
      Uri.parse('$kApiBase/classes/${widget.classId}/topics'),
    );
    request.headers['Authorization'] = 'Bearer ${widget.token}';
    request.fields['title'] = _titleController.text.trim();
    request.fields['notes_content'] = _notesController.text.trim();

    try {
      if (_pickedFile != null) {
        final bytes = await _pickedFile!.readAsBytes();
        request.files.add(
          http.MultipartFile.fromBytes(
            'file',
            bytes,
            filename: _pickedFile!.name,
          ),
        );
      }

      final response = await request.send();
      if (response.statusCode == 200) {
        if (mounted) {
          ScaffoldMessenger.of(context)
              .showSnackBar(const SnackBar(content: Text('Saved!')));
          Navigator.pop(context);
        }
      } else {
        if (mounted) {
          ScaffoldMessenger.of(context)
              .showSnackBar(const SnackBar(content: Text('Failed.')));
        }
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('Error.')));
      }
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: const Text('Upload Notes'),
          backgroundColor: Colors.blue,
          foregroundColor: Colors.white),
      body: Padding(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          children: [
            TextField(
                controller: _titleController,
                decoration: const InputDecoration(
                    labelText: 'Topic Title', border: OutlineInputBorder())),
            const SizedBox(height: 16),
            Row(
              children: [
                ElevatedButton.icon(
                    onPressed: _pickFile,
                    icon: const Icon(Icons.attach_file),
                    label: const Text('Attach PDF/Word')),
                if (_pickedFile != null)
                  Expanded(child: Text(_pickedFile!.name, overflow: TextOverflow.ellipsis)),
              ],
            ),
            const SizedBox(height: 16),
            Expanded(
                child: TextField(
                    controller: _notesController,
                    maxLines: null,
                    expands: true,
                    textAlignVertical: TextAlignVertical.top,
                    decoration: const InputDecoration(
                        labelText: 'Notes Content', border: OutlineInputBorder()))),
            const SizedBox(height: 20),
            ElevatedButton(
              onPressed: _isLoading ? null : _uploadNotes,
              style: ElevatedButton.styleFrom(
                  backgroundColor: Colors.blue,
                  foregroundColor: Colors.white,
                  minimumSize: const Size.fromHeight(50)),
              child: _isLoading
                  ? const CircularProgressIndicator(color: Colors.white)
                  : const Text('SAVE TOPIC'),
            ),
          ],
        ),
      ),
    );
  }
}

// --- STUDENT DASHBOARD ---
class StudentDashboard extends StatefulWidget {
  final String token;
  const StudentDashboard({super.key, required this.token});
  @override
  State<StudentDashboard> createState() => _StudentDashboardState();
}

class _StudentDashboardState extends State<StudentDashboard> {
  List<dynamic> _classes = [];
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _fetchClasses();
  }

  Future<void> _fetchClasses() async {
    try {
      final response = await http.get(Uri.parse('$kApiBase/student/my-classes'),
          headers: {"Authorization": "Bearer ${widget.token}"});
      if (!mounted) return;
      if (response.statusCode == 200) {
        setState(() {
          _classes = jsonDecode(response.body)['classes'];
          _isLoading = false;
        });
      } else {
        setState(() => _isLoading = false);
      }
    } catch (e) {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: const Text('Student Dashboard'),
          backgroundColor: Colors.green,
          foregroundColor: Colors.white,
          actions: [
            IconButton(
              icon: const Icon(Icons.logout),
              tooltip: 'Log out',
              onPressed: () => confirmAndLogout(context),
            ),
          ]),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : _classes.isEmpty
              ? const Center(child: Text('No classes found.'))
              : ListView.builder(
                  padding: const EdgeInsets.all(16),
                  itemCount: _classes.length,
                  itemBuilder: (context, index) {
                    final cls = _classes[index];
                    return Card(
                      child: ListTile(
                        leading: const Icon(Icons.book, color: Colors.green),
                        title: Text(cls['name']),
                        onTap: () => Navigator.push(
                            context,
                            MaterialPageRoute(
                                builder: (context) => StudentClassDetailsScreen(
                                    token: widget.token,
                                    classId: cls['id'],
                                    className: cls['name']))),
                      ),
                    );
                  },
                ),
    );
  }
}

// --- STUDENT CLASS DETAILS ---
class StudentClassDetailsScreen extends StatefulWidget {
  final String token;
  final int classId;
  final String className;
  const StudentClassDetailsScreen(
      {super.key, required this.token, required this.classId, required this.className});
  @override
  State<StudentClassDetailsScreen> createState() => _StudentClassDetailsScreenState();
}

class _StudentClassDetailsScreenState extends State<StudentClassDetailsScreen> {
  final _codeController = TextEditingController();
  bool _isJoining = false;

  @override
  void dispose() {
    _codeController.dispose();
    super.dispose();
  }

  Future<void> _joinLiveClass() async {
    final code = _codeController.text.trim();
    if (code.isEmpty) return;

    setState(() => _isJoining = true);
    try {
      final response = await http.post(
        Uri.parse('$kApiBase/live/join-room'),
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer ${widget.token}"
        },
        body: jsonEncode({"live_code": code}),
      );
      if (response.statusCode == 200) {
        final data = jsonDecode(response.body);
        if (mounted) {
          Navigator.push(
            context,
            MaterialPageRoute(
              builder: (context) => LiveAudioRoom(
                token: data['token'],
                roomName: data['room_name'],
                identity: data['identity'],
                isTeacher: false,
              ),
            ),
          );
        }
      } else {
        if (mounted) {
          ScaffoldMessenger.of(context)
              .showSnackBar(const SnackBar(content: Text('Invalid Live Code.')));
        }
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Error.')));
      }
    } finally {
      if (mounted) setState(() => _isJoining = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: Text(widget.className),
          backgroundColor: Colors.green,
          foregroundColor: Colors.white),
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24.0),
          child: Column(
            children: [
              const Icon(Icons.live_tv, size: 80, color: Colors.green),
              const SizedBox(height: 20),
              const Text('Join Live Class',
                  style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold)),
              const SizedBox(height: 20),
              TextField(
                  controller: _codeController,
                  textAlign: TextAlign.center,
                  style: const TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
                  decoration: const InputDecoration(
                      hintText: 'LIVE-1234', border: OutlineInputBorder())),
              const SizedBox(height: 24),
              ElevatedButton(
                onPressed: _isJoining ? null : _joinLiveClass,
                style: ElevatedButton.styleFrom(
                    backgroundColor: Colors.green,
                    foregroundColor: Colors.white,
                    minimumSize: const Size.fromHeight(50)),
                child: _isJoining
                    ? const CircularProgressIndicator(color: Colors.white)
                    : const Text('JOIN NOW', style: TextStyle(fontWeight: FontWeight.bold)),
              ),
              const SizedBox(height: 20),
              OutlinedButton.icon(
                onPressed: () => Navigator.push(
                    context,
                    MaterialPageRoute(
                        builder: (context) => StudentTopicsScreen(
                            token: widget.token,
                            classId: widget.classId,
                            className: widget.className))),
                icon: const Icon(Icons.book, color: Colors.green),
                label: const Text('View Notes & Topics',
                    style: TextStyle(color: Colors.green)),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

// --- STUDENT TOPICS LIST ---
class StudentTopicsScreen extends StatefulWidget {
  final String token;
  final int classId;
  final String className;
  const StudentTopicsScreen(
      {super.key, required this.token, required this.classId, required this.className});
  @override
  State<StudentTopicsScreen> createState() => _StudentTopicsScreenState();
}

class _StudentTopicsScreenState extends State<StudentTopicsScreen> {
  List<dynamic> _topics = [];
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _fetchTopics();
  }

  Future<void> _fetchTopics() async {
    try {
      final response = await http.get(
          Uri.parse('$kApiBase/student/classes/${widget.classId}/topics'),
          headers: {"Authorization": "Bearer ${widget.token}"});
      if (!mounted) return;
      if (response.statusCode == 200) {
        setState(() {
          _topics = jsonDecode(response.body)['topics'];
          _isLoading = false;
        });
      } else {
        setState(() => _isLoading = false);
      }
    } catch (e) {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: const Text('Notes & Topics'),
          backgroundColor: Colors.green,
          foregroundColor: Colors.white),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : _topics.isEmpty
              ? const Center(child: Text('No topics yet.'))
              : ListView.builder(
                  padding: const EdgeInsets.all(16),
                  itemCount: _topics.length,
                  itemBuilder: (context, index) {
                    final topic = _topics[index];
                    return Card(
                      child: ListTile(
                        leading: const Icon(Icons.article, color: Colors.green),
                        title: Text(topic['title']),
                        onTap: () => Navigator.push(
                            context,
                            MaterialPageRoute(
                                builder: (context) => TopicNotesScreen(
                                    title: topic['title'],
                                    notes: topic['notes_content'] ?? 'No notes.',
                                    filePath: topic['file_path']))),
                      ),
                    );
                  },
                ),
    );
  }
}

// --- STUDENT NOTES READER ---
class TopicNotesScreen extends StatelessWidget {
  final String title;
  final String notes;
  final String? filePath;
  const TopicNotesScreen({super.key, required this.title, required this.notes, this.filePath});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: const Text('Class Notes'),
          backgroundColor: Colors.green,
          foregroundColor: Colors.white),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title,
                style: const TextStyle(
                    fontSize: 24, fontWeight: FontWeight.bold, color: Colors.green)),
            const Divider(height: 30),
            if (filePath != null) ...[
              ElevatedButton.icon(
                onPressed: () async {
                  final messenger = ScaffoldMessenger.of(context);
                  final url = Uri.parse('$kApiBase/uploads/${Uri.encodeComponent(filePath!.split('/').last)}');
                  if (!await launchUrl(url, mode: LaunchMode.externalApplication)) {
                    messenger.showSnackBar(SnackBar(content: Text('Could not open $url')));
                  }
                },
                icon: const Icon(Icons.picture_as_pdf),
                label: const Text('Download Attached PDF'),
                style: ElevatedButton.styleFrom(
                    backgroundColor: Colors.red, foregroundColor: Colors.white),
              ),
              const SizedBox(height: 20),
            ],
            Text(notes, style: const TextStyle(fontSize: 16, height: 1.5)),
          ],
        ),
      ),
    );
  }
}

// --- LIVE AUDIO ROOM ---
class LiveAudioRoom extends StatefulWidget {
  final String token;
  final String roomName;
  final String identity;
  final bool isTeacher;
  // Teacher only (used for choosing / uploading slides)
  final int? classId;
  final String? apiToken;
  final String? initialSlideFile;
  const LiveAudioRoom(
      {super.key,
      required this.token,
      required this.roomName,
      required this.identity,
      required this.isTeacher,
      this.classId,
      this.apiToken,
      this.initialSlideFile});
  @override
  State<LiveAudioRoom> createState() => _LiveAudioRoomState();
}

class _LiveAudioRoomState extends State<LiveAudioRoom> {
  final lk.Room _room = lk.Room();
  lk.EventsListener<lk.RoomEvent>? _events;
  bool _isConnected = false;
  bool _isMuted = true;
  String? _error;

  // ---- Slides: the teacher shares a PDF, students follow ----
  String? _slideFile;
  String? _slideError;
  int _pageCount = 0;
  List<double> _ratios = [];
  bool _loadingInfo = false;
  int _teacherPage = 1; // the page the teacher is on
  int _viewPage = 1; // the page shown on this device
  bool _following = true; // students: follow the teacher's page
  Offset? _pointer; // pointer position, 0..1 of the slide
  DateTime _lastPointerSent = DateTime.fromMillisecondsSinceEpoch(0);
  Timer? _hidePointerTimer;
  Timer? _pointerExpiry;

  @override
  void initState() {
    super.initState();
    _room.addListener(_onRoomUpdate);
    _events = _room.createListener()
      ..on<lk.RoomDisconnectedEvent>((_) {
        if (mounted) setState(() => _isConnected = false);
      })
      ..on<lk.DataReceivedEvent>(_onData)
      ..on<lk.ParticipantConnectedEvent>(_onParticipantConnected);
    _connectToRoom();
  }

  void _onRoomUpdate() {
    if (mounted) setState(() {});
  }

  void _snack(String message) {
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
    }
  }

  Future<void> _connectToRoom() async {
    try {
      await _room.connect(kLiveKitUrl, widget.token);

      // Browsers block audio until it is explicitly started.
      try {
        await _room.startAudio();
      } catch (_) {}

      // On phones, play through the loudspeaker.
      if (!kIsWeb) {
        try {
          await lk.Hardware.instance.setSpeakerphoneOn(true);
        } catch (_) {}
      }

      if (!mounted) return;
      setState(() => _isConnected = true);

      if (widget.isTeacher) {
        // Teacher starts with the microphone ON.
        await _setMic(true);
        if (widget.initialSlideFile != null) {
          await _showDocument(widget.initialSlideFile!);
        }
      } else {
        // Students ask the teacher which slide is showing.
        _requestSlideState();
      }
    } catch (e) {
      if (mounted) setState(() => _error = 'Failed to connect: $e');
    }
  }

  Future<void> _setMic(bool enable) async {
    try {
      await _room.localParticipant?.setMicrophoneEnabled(enable);
      if (mounted) setState(() => _isMuted = !enable);
    } catch (e) {
      _snack('Microphone error: $e. Check microphone permission and that a mic is connected.');
    }
  }

  Future<void> _toggleMic() async {
    try {
      await _room.startAudio();
    } catch (_) {}
    await _setMic(_isMuted);
  }

  // ------------------------------------------------------------------
  // Sending and receiving slide messages (tiny messages over LiveKit)
  // ------------------------------------------------------------------
  Future<void> _send(Map<String, dynamic> message, {bool reliable = true}) async {
    try {
      await _room.localParticipant
          ?.publishData(utf8.encode(jsonEncode(message)), reliable: reliable);
    } catch (_) {}
  }

  int _asInt(dynamic value, [int fallback = 1]) => value is num ? value.toInt() : fallback;

  void _requestSlideState() {
    _send({'t': 'req'});
    Future.delayed(const Duration(seconds: 2), () {
      if (mounted && _slideFile == null) _send({'t': 'req'});
    });
    Future.delayed(const Duration(seconds: 5), () {
      if (mounted && _slideFile == null) _send({'t': 'req'});
    });
  }

  void _broadcastDoc() {
    if (_slideFile == null) return;
    _send({'t': 'doc', 'file': _slideFile, 'page': _teacherPage});
  }

  void _onParticipantConnected(lk.ParticipantConnectedEvent event) {
    // A student just joined: tell them which slide is showing.
    if (widget.isTeacher && _slideFile != null) {
      Future.delayed(const Duration(seconds: 1), _broadcastDoc);
    }
  }

  void _onData(lk.DataReceivedEvent event) {
    if (!mounted) return;

    Map<String, dynamic> message;
    try {
      final decoded = jsonDecode(utf8.decode(event.data));
      if (decoded is! Map<String, dynamic>) return;
      message = decoded;
    } catch (_) {
      return;
    }
    final type = message['t'];

    if (widget.isTeacher) {
      // The teacher only answers "which slide?" questions.
      if (type == 'req') _broadcastDoc();
      return;
    }

    // Students only obey the teacher.
    final sender = event.participant?.identity ?? '';
    if (!sender.startsWith('Teacher')) return;

    if (type == 'doc') {
      final file = message['file']?.toString();
      if (file == null || file.isEmpty) return;
      final page = _asInt(message['page']);
      final changed = file != _slideFile;
      setState(() {
        _slideFile = file;
        _teacherPage = page;
        if (changed) {
          _following = true;
          _pointer = null;
          _slideError = null;
        }
        if (_following) _viewPage = page;
      });
      if (changed) _loadSlideInfo(file);
    } else if (type == 'page') {
      final page = _asInt(message['page']);
      setState(() {
        _teacherPage = page;
        if (_following) _viewPage = page;
        _pointer = null;
      });
      _prefetch(page + 1);
    } else if (type == 'ptr') {
      if (message['on'] == false) {
        setState(() => _pointer = null);
        return;
      }
      final x = message['x'];
      final y = message['y'];
      if (x is num && y is num) {
        setState(() => _pointer = Offset(
            math.min(1.0, math.max(0.0, x.toDouble())),
            math.min(1.0, math.max(0.0, y.toDouble()))));
        // Hide the dot if no update arrives for a moment.
        _pointerExpiry?.cancel();
        _pointerExpiry = Timer(const Duration(seconds: 3), () {
          if (mounted) setState(() => _pointer = null);
        });
      }
    } else if (type == 'stop') {
      setState(() {
        _slideFile = null;
        _pointer = null;
        _slideError = null;
      });
    }
  }

  // ------------------------------------------------------------------
  // Slides
  // ------------------------------------------------------------------
  String _pageUrl(String file, int page) =>
      '$kApiBase/slides/${Uri.encodeComponent(file)}/page/$page';

  Future<void> _loadSlideInfo(String file) async {
    if (mounted) {
      setState(() {
        _loadingInfo = true;
        _pageCount = 0;
        _ratios = [];
        _slideError = null;
      });
    }
    try {
      final response =
          await http.get(Uri.parse('$kApiBase/slides/${Uri.encodeComponent(file)}/info'));
      if (!mounted || file != _slideFile) return;
      if (response.statusCode == 200) {
        final data = jsonDecode(response.body);
        final ratios = (data['sizes'] as List).map<double>((size) {
          final w = (size[0] as num).toDouble();
          final h = (size[1] as num).toDouble();
          return h <= 0 ? 1.0 : w / h;
        }).toList();
        setState(() {
          _pageCount = _asInt(data['pages'], 0);
          _ratios = ratios;
          _loadingInfo = false;
          if (_viewPage > _pageCount && _pageCount > 0) _viewPage = _pageCount;
        });
        _prefetch(_viewPage + 1);
      } else {
        setState(() {
          _loadingInfo = false;
          _slideError = 'Could not load the slides.';
        });
      }
    } catch (e) {
      if (mounted && file == _slideFile) {
        setState(() {
          _loadingInfo = false;
          _slideError = 'Could not load the slides (connection error).';
        });
      }
    }
  }

  void _prefetch(int page) {
    final file = _slideFile;
    if (!mounted || file == null || page < 1 || page > _pageCount) return;
    precacheImage(NetworkImage(_pageUrl(file, page)), context).catchError((_) {});
  }

  // Teacher: start showing a PDF to everyone
  Future<void> _showDocument(String file) async {
    setState(() {
      _slideFile = file;
      _teacherPage = 1;
      _viewPage = 1;
      _pointer = null;
      _slideError = null;
    });
    _send({'t': 'doc', 'file': file, 'page': 1});
    await _loadSlideInfo(file);
  }

  // Teacher: stop showing slides
  void _stopSlides() {
    setState(() {
      _slideFile = null;
      _pointer = null;
      _slideError = null;
    });
    _send({'t': 'stop'});
  }

  void _goToPage(int page) {
    if (_pageCount == 0) return;
    final p = math.min(math.max(page, 1), _pageCount);
    if (widget.isTeacher) {
      setState(() {
        _teacherPage = p;
        _viewPage = p;
        _pointer = null;
      });
      _send({'t': 'page', 'page': p});
    } else {
      setState(() {
        _viewPage = p;
        _following = (p == _teacherPage);
      });
    }
    _prefetch(p + 1);
  }

  void _backToTeacher() {
    setState(() {
      _following = true;
      _viewPage = _teacherPage;
    });
  }

  // Teacher: pointer ("laser dot") shown to everyone
  void _sendPointer(Offset local, Size size) {
    if (!widget.isTeacher || size.width <= 0 || size.height <= 0) return;
    final x = math.min(1.0, math.max(0.0, local.dx / size.width));
    final y = math.min(1.0, math.max(0.0, local.dy / size.height));
    _hidePointerTimer?.cancel();
    setState(() => _pointer = Offset(x, y));

    final now = DateTime.now();
    if (now.difference(_lastPointerSent).inMilliseconds >= 100) {
      _lastPointerSent = now;
      _send({
        't': 'ptr',
        'x': double.parse(x.toStringAsFixed(4)),
        'y': double.parse(y.toStringAsFixed(4)),
      }, reliable: false);
    }
  }

  void _hidePointer({bool immediately = false}) {
    _hidePointerTimer?.cancel();
    void hide() {
      if (!mounted) return;
      setState(() => _pointer = null);
      _send({'t': 'ptr', 'on': false});
    }

    if (immediately) {
      hide();
    } else {
      _hidePointerTimer = Timer(const Duration(milliseconds: 1500), hide);
    }
  }

  // Teacher: choose one of the PDFs already uploaded to this class
  Future<void> _openSlidePicker() async {
    final classId = widget.classId;
    final apiToken = widget.apiToken;
    if (classId == null || apiToken == null) {
      _snack('Slides are not available here.');
      return;
    }

    List<dynamic> docs = [];
    String? loadError;
    try {
      final response = await http.get(
          Uri.parse('$kApiBase/classes/$classId/documents'),
          headers: {"Authorization": "Bearer $apiToken"});
      if (response.statusCode == 200) {
        docs = jsonDecode(response.body)['documents'];
      } else {
        loadError = 'Could not load your PDFs (${response.statusCode}).';
      }
    } catch (_) {
      loadError = 'Connection error.';
    }
    if (!mounted) return;

    await showModalBottomSheet(
      context: context,
      builder: (sheetCtx) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const ListTile(
                title: Text('Choose slides', style: TextStyle(fontWeight: FontWeight.bold))),
            if (loadError != null)
              Padding(padding: const EdgeInsets.all(16), child: Text(loadError)),
            if (loadError == null && docs.isEmpty)
              const Padding(
                  padding: EdgeInsets.all(16),
                  child: Text('No PDFs have been uploaded for this class yet.')),
            Flexible(
              child: ListView(
                shrinkWrap: true,
                children: [
                  for (final d in docs)
                    ListTile(
                      leading: const Icon(Icons.picture_as_pdf, color: Colors.red),
                      title: Text('${d['title']}'),
                      subtitle: Text('${d['file']}', overflow: TextOverflow.ellipsis),
                      onTap: () {
                        Navigator.pop(sheetCtx);
                        _showDocument('${d['file']}');
                      },
                    ),
                ],
              ),
            ),
            ListTile(
              leading: const Icon(Icons.upload_file),
              title: const Text('Upload a new PDF'),
              onTap: () {
                Navigator.pop(sheetCtx);
                _uploadNewPdf();
              },
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _uploadNewPdf() async {
    final classId = widget.classId;
    final apiToken = widget.apiToken;
    if (classId == null || apiToken == null) return;

    final List<PlatformFile> files = await FilePicker.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['pdf'],
    );
    if (files.isEmpty) return;
    final picked = files.first;

    try {
      final pdfBytes = await picked.readAsBytes();
      final title = picked.name.replaceAll(RegExp(r'\.pdf$', caseSensitive: false), '');
      final request =
          http.MultipartRequest('POST', Uri.parse('$kApiBase/classes/$classId/topics'));
      request.headers['Authorization'] = 'Bearer $apiToken';
      request.fields['title'] = title;
      request.fields['notes_content'] = 'Slides shared in a live class';
      request.files.add(
          http.MultipartFile.fromBytes('file', pdfBytes, filename: picked.name));
      final streamed = await request.send();
      final response = await http.Response.fromStream(streamed);
      if (!mounted) return;
      if (response.statusCode == 200) {
        final savedPath = jsonDecode(response.body)['file_path'];
        if (savedPath is String && savedPath.isNotEmpty) {
          await _showDocument(savedPath.replaceAll('\\', '/').split('/').last);
          return;
        }
      }
      _snack('Could not upload the PDF.');
    } catch (e) {
      _snack('Connection error while uploading.');
    }
  }

  // ------------------------------------------------------------------
  // Screen
  // ------------------------------------------------------------------
  @override
  void dispose() {
    _hidePointerTimer?.cancel();
    _pointerExpiry?.cancel();
    _events?.dispose();
    _room.removeListener(_onRoomUpdate);
    _room.disconnect();
    _room.dispose();
    super.dispose();
  }

  Widget _micButton({required double iconSize, required double padding}) {
    return ElevatedButton(
      onPressed: _isConnected ? _toggleMic : null,
      style: ElevatedButton.styleFrom(
        backgroundColor: _isMuted ? Colors.red : Colors.green,
        padding: EdgeInsets.all(padding),
        shape: const CircleBorder(),
      ),
      child: Icon(_isMuted ? Icons.mic_off : Icons.mic, color: Colors.white, size: iconSize),
    );
  }

  Widget _pointerDot() {
    return IgnorePointer(
      child: Container(
        width: 24,
        height: 24,
        decoration: BoxDecoration(
          color: const Color(0x99FF1744),
          shape: BoxShape.circle,
          border: Border.all(color: Colors.white, width: 2),
          boxShadow: const [BoxShadow(color: Colors.black38, blurRadius: 6)],
        ),
      ),
    );
  }

  Widget _buildSlideViewer() {
    final file = _slideFile;
    if (file == null) return const SizedBox.shrink();

    if (_slideError != null) {
      return Center(
          child: Text(_slideError!,
              textAlign: TextAlign.center, style: const TextStyle(color: Colors.white70)));
    }
    if (_loadingInfo || _pageCount == 0) {
      return const Center(child: CircularProgressIndicator());
    }

    final index = math.min(math.max(_viewPage - 1, 0), _ratios.length - 1);
    final ratio = (index >= 0 && _ratios[index] > 0) ? _ratios[index] : 4 / 3;
    final url = _pageUrl(file, _viewPage);
    final showPointer = _pointer != null && _viewPage == _teacherPage;

    return Center(
      child: AspectRatio(
        aspectRatio: ratio,
        child: LayoutBuilder(
          builder: (context, constraints) {
            final size = constraints.biggest;
            Widget slide = Stack(
              fit: StackFit.expand,
              children: [
                Container(color: Colors.white),
                Image.network(
                  url,
                  fit: BoxFit.fill,
                  gaplessPlayback: true,
                  loadingBuilder: (context, child, progress) => progress == null
                      ? child
                      : const Center(child: CircularProgressIndicator()),
                  errorBuilder: (context, error, stack) => const Center(
                      child: Text('Could not load this page',
                          style: TextStyle(color: Colors.black54))),
                ),
                if (showPointer)
                  Positioned(
                    left: _pointer!.dx * size.width - 12,
                    top: _pointer!.dy * size.height - 12,
                    child: _pointerDot(),
                  ),
              ],
            );

            if (widget.isTeacher) {
              slide = MouseRegion(
                onHover: (event) => _sendPointer(event.localPosition, size),
                onExit: (_) => _hidePointer(immediately: true),
                child: GestureDetector(
                  onPanDown: (d) => _sendPointer(d.localPosition, size),
                  onPanUpdate: (d) => _sendPointer(d.localPosition, size),
                  onPanEnd: (_) => _hidePointer(),
                  onPanCancel: () => _hidePointer(),
                  child: slide,
                ),
              );
            }
            return slide;
          },
        ),
      ),
    );
  }

  Widget _participantStrip(List<lk.Participant> participants) {
    return SizedBox(
      height: 52,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        itemCount: participants.length,
        separatorBuilder: (_, __) => const SizedBox(width: 8),
        itemBuilder: (context, index) {
          final p = participants[index];
          final isTeacher = p.identity.startsWith('Teacher');
          final muted = p.isMuted;
          return Container(
            padding: const EdgeInsets.symmetric(horizontal: 10),
            decoration: BoxDecoration(
                color: Colors.grey[800], borderRadius: BorderRadius.circular(20)),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(isTeacher ? Icons.person : Icons.school,
                    size: 16,
                    color: isTeacher ? Colors.lightBlueAccent : Colors.lightGreenAccent),
                const SizedBox(width: 6),
                Text(p.identity, style: const TextStyle(color: Colors.white, fontSize: 13)),
                const SizedBox(width: 6),
                Icon(muted ? Icons.mic_off : Icons.mic,
                    size: 16, color: muted ? Colors.red : Colors.green),
              ],
            ),
          );
        },
      ),
    );
  }

  Widget _buildControls() {
    final hasSlides = _slideFile != null;

    if (!hasSlides) {
      return Padding(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          children: [
            if (widget.isTeacher)
              Padding(
                padding: const EdgeInsets.only(bottom: 16),
                child: OutlinedButton.icon(
                  onPressed: _isConnected ? _openSlidePicker : null,
                  style: OutlinedButton.styleFrom(side: const BorderSide(color: Colors.white54)),
                  icon: const Icon(Icons.slideshow, color: Colors.white),
                  label: const Text('Show slides', style: TextStyle(color: Colors.white)),
                ),
              ),
            _micButton(iconSize: 40, padding: 20),
            const SizedBox(height: 10),
            Text(_isMuted ? 'Muted' : 'Unmuted',
                style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold)),
          ],
        ),
      );
    }

    return Container(
      color: Colors.black26,
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
      child: Row(
        children: [
          IconButton(
            icon: const Icon(Icons.chevron_left),
            color: Colors.white,
            disabledColor: Colors.white24,
            onPressed: _viewPage > 1 ? () => _goToPage(_viewPage - 1) : null,
          ),
          Text('$_viewPage / ${_pageCount == 0 ? '-' : _pageCount}',
              style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold)),
          IconButton(
            icon: const Icon(Icons.chevron_right),
            color: Colors.white,
            disabledColor: Colors.white24,
            onPressed: _viewPage < _pageCount ? () => _goToPage(_viewPage + 1) : null,
          ),
          if (!widget.isTeacher && !_following)
            TextButton(onPressed: _backToTeacher, child: const Text('Back to teacher')),
          const Spacer(),
          if (widget.isTeacher) ...[
            IconButton(
              icon: const Icon(Icons.slideshow),
              color: Colors.white,
              tooltip: 'Change slides',
              onPressed: _openSlidePicker,
            ),
            IconButton(
              icon: const Icon(Icons.close),
              color: Colors.white,
              tooltip: 'Stop showing slides',
              onPressed: _stopSlides,
            ),
          ],
          _micButton(iconSize: 28, padding: 12),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final participants = <lk.Participant>[
      if (_room.localParticipant != null) _room.localParticipant!,
      ..._room.remoteParticipants.values,
    ];
    final hasSlides = _slideFile != null;

    return Scaffold(
      backgroundColor: Colors.grey[900],
      appBar: AppBar(
          title: Text(widget.roomName),
          backgroundColor: Colors.black,
          foregroundColor: Colors.white),
      body: Column(
        children: [
          Container(
            width: double.infinity,
            padding: EdgeInsets.all(hasSlides ? 8 : 16),
            color: Colors.black26,
            child: Column(
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Icon(Icons.graphic_eq,
                        color: _isConnected ? Colors.green : Colors.orange),
                    const SizedBox(width: 10),
                    Flexible(
                      child: Text(
                        _error ?? (_isConnected ? 'Connected to Audio Room' : 'Connecting...'),
                        style: const TextStyle(color: Colors.white, fontSize: 16),
                      ),
                    ),
                  ],
                ),
                if (_isConnected && !_room.canPlaybackAudio)
                  Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: ElevatedButton.icon(
                      onPressed: () async {
                        await _room.startAudio();
                        if (mounted) setState(() {});
                      },
                      icon: const Icon(Icons.volume_up),
                      label: const Text('Tap to enable sound'),
                    ),
                  ),
              ],
            ),
          ),
          if (hasSlides)
            Expanded(
              child: Container(
                width: double.infinity,
                color: Colors.black,
                padding: const EdgeInsets.all(8),
                child: _buildSlideViewer(),
              ),
            ),
          if (hasSlides)
            _participantStrip(participants)
          else
            Expanded(
              child: ListView.builder(
                padding: const EdgeInsets.all(16),
                itemCount: participants.length,
                itemBuilder: (context, index) {
                  final p = participants[index];
                  final isTeacher = p.identity.startsWith('Teacher');
                  final muted = p.isMuted;
                  return Card(
                    color: Colors.grey[800],
                    margin: const EdgeInsets.only(bottom: 10),
                    child: ListTile(
                      leading: CircleAvatar(
                        backgroundColor: isTeacher ? Colors.blue : Colors.green,
                        child: Icon(isTeacher ? Icons.person : Icons.school,
                            color: Colors.white),
                      ),
                      title: Text(p.identity,
                          style: const TextStyle(
                              color: Colors.white, fontWeight: FontWeight.bold)),
                      trailing: Icon(muted ? Icons.mic_off : Icons.mic,
                          color: muted ? Colors.red : Colors.green),
                    ),
                  );
                },
              ),
            ),
          SafeArea(top: false, child: _buildControls()),
        ],
      ),
    );
  }
}