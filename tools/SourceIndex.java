import com.sun.source.tree.*;
import com.sun.source.util.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.*;
import javax.lang.model.element.*;
import javax.lang.model.type.TypeKind;
import javax.tools.*;

/** Emit method declarations and expression facts as TSV, never generate or run fixture classes. */
public final class SourceIndex extends TreePathScanner<Void, Void> {
    private final Trees trees;
    private final CompilationUnitTree unit;
    private final SourcePositions positions;
    private String method;

    private SourceIndex(Trees trees, CompilationUnitTree unit) {
        this.trees = trees;
        this.unit = unit;
        this.positions = trees.getSourcePositions();
    }

    private long start(Tree tree) {
        return unit.getLineMap().getLineNumber(positions.getStartPosition(unit, tree));
    }

    private long end(Tree tree) {
        return unit.getLineMap().getLineNumber(positions.getEndPosition(unit, tree) - 1);
    }

    private static String key(Element e) {
        return e.getEnclosingElement() + "." + e;
    }

    @Override public Void visitMethod(MethodTree node, Void unused) {
        Element symbol = trees.getElement(getCurrentPath());
        if (symbol.getKind() != ElementKind.METHOD || node.getBody() == null) return null;
        method = key(symbol);
        var file = Path.of(unit.getSourceFile().toUri()).getFileName();
        System.out.printf("method\t%s\t%s\t%d\t%d%n", method, file, start(node), end(node));
        scan(node.getBody(), null);
        method = null;
        return null;
    }

    // A local/anonymous class or lambda body need not execute when its enclosing method does.
    @Override public Void visitClass(ClassTree node, Void unused) {
        return method == null ? super.visitClass(node, unused) : null;
    }
    @Override public Void visitLambdaExpression(LambdaExpressionTree node, Void unused) { return null; }

    @Override public Void visitIf(IfTree node, Void unused) {
        collect(node.getCondition()); // a failure in the body depends on this guard
        return super.visitIf(node, unused);
    }
    @Override public Void visitAssert(AssertTree node, Void unused) {
        collect(node.getCondition());
        return null;
    }
    @Override public Void visitReturn(ReturnTree node, Void unused) {
        collect(node.getExpression());
        return null;
    }
    @Override public Void visitThrow(ThrowTree node, Void unused) {
        collect(node.getExpression());
        return null;
    }
    @Override public Void visitExpressionStatement(ExpressionStatementTree node, Void unused) {
        collect(node.getExpression());
        return null;
    }

    // Attribute calls to the statement that consumes them. Follow local initializers, not
    // every call preceding a failure. This is not reaching-definitions analysis.
    private void collect(ExpressionTree expression) {
        if (method == null || expression == null) return;
        Tree statement = getCurrentPath().getLeaf();
        new TreePathScanner<Void, Void>() {
            final Set<Element> seen = new HashSet<>();

            void fact(Tree node, String kind, Object value) {
                System.out.printf("%s\t%s\t%d\t%d\t%d\t%s%n", kind, method,
                        start(statement), end(statement), start(node), value);
            }

            @Override public Void visitIdentifier(IdentifierTree node, Void unused) {
                Element ref = trees.getElement(getCurrentPath());
                if (ref != null && ref.getKind() == ElementKind.LOCAL_VARIABLE && seen.add(ref)) {
                    TreePath path = trees.getPath(ref);
                    if (path != null && path.getLeaf() instanceof VariableTree var && var.getInitializer() != null)
                        scan(new TreePath(path, var.getInitializer()), null);
                }
                return null;
            }

            @Override public Void visitMethodInvocation(MethodInvocationTree node, Void unused) {
                Element target = trees.getElement(getCurrentPath());
                // A standalone call is only evidence at a matching frame, not a return dependency.
                String kind = statement instanceof ExpressionStatementTree ? "statement_call" : "call";
                if (target != null) fact(node, kind, key(target));
                return super.visitMethodInvocation(node, unused);
            }

            @Override public Void visitLiteral(LiteralTree node, Void unused) {
                if (node.getValue() instanceof Number n) fact(node, "number", n);
                return null;
            }

            void operand(BinaryTree node, String kind, ExpressionTree operand) {
                while (operand instanceof ParenthesizedTree parens) operand = parens.getExpression();
                if (operand instanceof LiteralTree literal && literal.getValue() instanceof Number number)
                    fact(node, kind, number);
            }

            @Override public Void visitBinary(BinaryTree node, Void unused) {
                switch (node.getKind()) {
                    case DIVIDE -> {
                        TypeKind kind = trees.getTypeMirror(getCurrentPath()).getKind();
                        if (kind == TypeKind.INT || kind == TypeKind.LONG)
                            operand(node, "divisor", node.getRightOperand());
                    }
                    case GREATER_THAN, LESS_THAN -> {
                        operand(node, "strict", node.getLeftOperand());
                        operand(node, "strict", node.getRightOperand());
                    }
                    default -> { }
                }
                return super.visitBinary(node, unused);
            }

            @Override public Void visitClass(ClassTree node, Void unused) { return null; }
            @Override public Void visitLambdaExpression(LambdaExpressionTree node, Void unused) { return null; }
        }.scan(new TreePath(getCurrentPath(), expression), null);
    }

    public static void main(String[] names) throws Exception {
        JavaCompiler compiler = ToolProvider.getSystemJavaCompiler();
        var errors = new DiagnosticCollector<JavaFileObject>();
        try (var files = compiler.getStandardFileManager(errors, Locale.ROOT, StandardCharsets.UTF_8)) {
            var task = (JavacTask) compiler.getTask(null, files, errors,
                    List.of("-proc:none", "-classpath", ".", "-sourcepath", "."), null,
                    files.getJavaFileObjects(names));
            var units = task.parse();
            task.analyze();
            for (var diagnostic : errors.getDiagnostics()) {
                if (diagnostic.getKind() == Diagnostic.Kind.ERROR)
                    throw new IllegalArgumentException(diagnostic.getCode() + " at line " + diagnostic.getLineNumber());
            }
            for (var unit : units) new SourceIndex(Trees.instance(task), unit).scan(unit, null);
        }
    }
}
