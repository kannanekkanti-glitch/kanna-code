import 'package:flutter_test/flutter_test.dart';
import 'package:kanna/app/app.dart';

void main() {
  testWidgets('KANNA app boots cleanly', (WidgetTester tester) async {
    await tester.pumpWidget(const KannaApp());
    await tester.pump();
    expect(find.byType(KannaApp), findsOneWidget);
  });
}
