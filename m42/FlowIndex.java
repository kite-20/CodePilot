import com.sun.source.tree.*;
import com.sun.source.util.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.*;
import javax.lang.model.element.*;
import javax.tools.*;

/** V2 reads only the visible compilation units. No annotation processing or class generation. */
public final class FlowIndex extends TreePathScanner<Void, Void> {
    final Trees trees;
    final CompilationUnitTree unit;
    final SourcePositions pos;
    final Map<Element,TreePath> defs = new HashMap<>();
    record Scope(Map<Element,TreePath> defs, Set<Element> uncertain) {}
    final Set<Element> uncertain = new HashSet<>();
    final Map<Tree,Scope> history = new IdentityHashMap<>();
    void define(Element e, TreePath rhs) {
        history.put(rhs.getLeaf(), new Scope(Map.copyOf(defs), Set.copyOf(uncertain)));
        uncertain.remove(e); defs.put(e, rhs);
    }
    Scope scope(TreePath use) {
        for(TreePath t=use;t!=null;t=t.getParentPath()) {
            Scope snapshot=history.get(t.getLeaf());
            if(snapshot!=null) return snapshot;
        }
        return new Scope(defs,uncertain);
    }
    String key;
    int conditional;

    FlowIndex(Trees trees, CompilationUnitTree unit) {
        this.trees=trees; this.unit=unit; this.pos=trees.getSourcePositions();
    }
    long line(Tree t) { return unit.getLineMap().getLineNumber(pos.getStartPosition(unit,t)); }
    long last(Tree t) { return unit.getLineMap().getLineNumber(pos.getEndPosition(unit,t)-1); }
    String id(Element e) { return e.getEnclosingElement()+"."+e; }
    void emit(String type, Object... fields) {
        StringJoiner out = new StringJoiner("\t");
        out.add(type).add(key);
        for (Object x:fields) out.add(x.toString().replaceAll("[\\r\\n\\t]", " "));
        System.out.println(out);
    }
    @Override public Void visitMethod(MethodTree node, Void p) {
        Element e = trees.getElement(getCurrentPath());
        if (e.getKind()!=ElementKind.METHOD || node.getBody()==null) return null;
        key=id(e); defs.clear(); history.clear(); uncertain.clear(); conditional=0;
        emit("method", Path.of(unit.getSourceFile().toUri()).getFileName(), line(node),last(node),
             node.getReturnType(),String.join(",",node.getParameters().stream().map(v->v.getName().toString()).toList()));
        scan(node.getBody(),null); key=null; return null;
    }
    @Override public Void visitClass(ClassTree n,Void p) { return key==null ? super.visitClass(n,p) : null; }
    @Override public Void visitLambdaExpression(LambdaExpressionTree n,Void p) { return null; }
    @Override public Void visitVariable(VariableTree n,Void p) {
        if(key!=null && n.getInitializer()!=null) {
            Element symbol=trees.getElement(getCurrentPath());
            if(symbol!=null) define(symbol,new TreePath(getCurrentPath(),n.getInitializer()));
        }
        return null;
    }
    void write(ExpressionTree lhs,ExpressionTree rhs) {
        Element e=trees.getElement(new TreePath(getCurrentPath(),lhs));
        if(e==null || (e.getKind()!=ElementKind.LOCAL_VARIABLE && e.getKind()!=ElementKind.PARAMETER)) return;
        if(conditional>0 || rhs==null) {
            uncertain.add(e); defs.remove(e); emit("unknown",line(lhs),e);
        } else {
            // Follow a use at its definition point, not the environment at the later return.
            define(e,new TreePath(getCurrentPath(),rhs));
        }
    }
    @Override public Void visitAssignment(AssignmentTree n,Void p) { write(n.getVariable(),n.getExpression()); return null; }
    @Override public Void visitCompoundAssignment(CompoundAssignmentTree n,Void p) { write(n.getVariable(),null); return null; }
    @Override public Void visitUnary(UnaryTree n,Void p) {
        switch(n.getKind()) {
            case POSTFIX_INCREMENT, POSTFIX_DECREMENT, PREFIX_INCREMENT, PREFIX_DECREMENT -> write(n.getExpression(),null);
            default -> { }
        }
        return null;
    }
    @Override public Void visitIf(IfTree n,Void p) {
        if(key!=null) emit("guard",line(n));
        collect(n.getCondition(),"guard");
        conditional++; scan(n.getThenStatement(),p); scan(n.getElseStatement(),p); conditional--; return null;
    }
    @Override public Void scan(Tree n,Void p) {
        boolean branch = n instanceof ForLoopTree || n instanceof WhileLoopTree || n instanceof DoWhileLoopTree
                || n instanceof EnhancedForLoopTree || n instanceof SwitchTree || n instanceof TryTree;
        if(branch) {conditional++; if(key!=null) emit("branch",line(n),n.getKind());}
        super.scan(n,p);
        if(branch) conditional--;
        return null;
    }
    @Override public Void visitReturn(ReturnTree n,Void p) {
        if(key!=null && n.getExpression()!=null) {emit("return",line(n),last(n),n.getExpression().getKind());collect(n.getExpression(),"return");}
        return null;
    }
    @Override public Void visitThrow(ThrowTree n,Void p) { collect(n.getExpression(),"throw");return null; }
    @Override public Void visitAssert(AssertTree n,Void p) { collect(n.getCondition(),"assert");return null; }
    @Override public Void visitExpressionStatement(ExpressionStatementTree n,Void p) {
        if(n.getExpression() instanceof MethodInvocationTree) collect(n.getExpression(),"statement");
        return super.visitExpressionStatement(n,p);
    }

    String symbolic(TreePath path, int depth) {
        Tree x=path.getLeaf();
        if(depth>6 || x.toString().length()>120) return "?";
        if(x instanceof IdentifierTree) {
            Element e=trees.getElement(path);
            if(e==null || scope(path).uncertain().contains(e)) return "?";
            if(scope(path).defs().containsKey(e)) {
                TreePath def=scope(path).defs().get(e);
                if(pos.getStartPosition(unit,def.getLeaf())>=pos.getStartPosition(unit,x)) return "?";
                return symbolic(def,depth+1);
            }
            if(e!=null && e.getKind()==ElementKind.PARAMETER) return "$"+x;
        }
        if(x instanceof MethodInvocationTree call) {
            StringJoiner args=new StringJoiner(", ",call.getMethodSelect()+"(",")");
            for(ExpressionTree arg:call.getArguments()) args.add(symbolic(new TreePath(path,arg),depth+1));
            return args.toString();
        }
        if(x instanceof BinaryTree b) {
            String op=switch(x.getKind()) {case PLUS->"+";case MINUS->"-";case MULTIPLY->"*";case DIVIDE->"/";default->null;};
            if(op!=null) return "("+symbolic(new TreePath(path,b.getLeftOperand()),depth+1)+op+
                symbolic(new TreePath(path,b.getRightOperand()),depth+1)+")";
        }
        return x.toString();
    }
    void collect(ExpressionTree expr,String role) {
        if(key==null || expr==null) return;
        Tree statement=getCurrentPath().getLeaf();
        new TreePathScanner<Void,Void>() {
            final Set<Tree> seen=Collections.newSetFromMap(new IdentityHashMap<>());
            @Override public Void visitIdentifier(IdentifierTree n,Void p) {
                Element e=trees.getElement(getCurrentPath());
                TreePath def=e==null ? null : scope(getCurrentPath()).defs().get(e);
                if(def!=null && seen.add(def.getLeaf()) && pos.getStartPosition(unit,def.getLeaf())<pos.getStartPosition(unit,n)) {
                    emit("def",line(n),n,line(def.getLeaf()),role);
                    scan(def,null);
                } else if(e!=null && e.getKind()==ElementKind.PARAMETER) emit("param",line(n),n,role);
                return null;
            }
            @Override public Void visitMethodInvocation(MethodInvocationTree n,Void p) {
                Element e=trees.getElement(getCurrentPath());
                if(e instanceof ExecutableElement callee) {
                    List<Object> args=new ArrayList<>(List.of(line(statement),last(statement),line(n),role,id(e),n.toString()));
                    for(int i=0;i<Math.min(n.getArguments().size(),callee.getParameters().size());i++) {
                        args.add(callee.getParameters().get(i).getSimpleName());
                        args.add(symbolic(new TreePath(getCurrentPath(),n.getArguments().get(i)),0));
                    }
                    emit("call",args.toArray());
                }
                return super.visitMethodInvocation(n,p);
            }
            @Override public Void visitBinary(BinaryTree n,Void p) {
                emit("op",line(n),n.getKind(),role);return super.visitBinary(n,p);
            }
            @Override public Void visitLiteral(LiteralTree n,Void p) {
                if(n.getValue() instanceof Number) emit("number",line(n),n.getValue(),role);
                return null;
            }
            @Override public Void visitClass(ClassTree n,Void p) {return null;}
            @Override public Void visitLambdaExpression(LambdaExpressionTree n,Void p) {return null;}
        }.scan(new TreePath(getCurrentPath(),expr),null);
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
            for (var unit : units) new FlowIndex(Trees.instance(task), unit).scan(unit, null);
        }
    }
}

