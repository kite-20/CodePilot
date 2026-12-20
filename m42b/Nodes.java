import com.sun.source.tree.*;
import com.sun.source.util.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.*;
import javax.lang.model.element.*;
import javax.lang.model.type.TypeKind;
import javax.tools.*;

/** Only scan the original source. Emit typed, single-site alternatives, never accept edits. */
public final class Nodes extends TreePathScanner<Void,Void> {
    final Trees trees;
    final CompilationUnitTree unit;
    final SourcePositions pos;
    final String source;
    final String file;
    MethodTree method;
    String key;
    final Map<String,Integer> names = new HashMap<>();
    final Map<Element,VariableTree> visible = new LinkedHashMap<>();

    Nodes(Trees trees, CompilationUnitTree unit) throws Exception {
        this.trees=trees; this.unit=unit; pos=trees.getSourcePositions();
        source=unit.getSourceFile().getCharContent(true).toString();
        file=Path.of(unit.getSourceFile().toUri()).getFileName().toString();
    }
    int start(Tree t) {return Math.toIntExact(pos.getStartPosition(unit,t));}
    int end(Tree t) {return Math.toIntExact(pos.getEndPosition(unit,t));}
    String src(Tree t) {return source.substring(start(t),end(t));}
    TreePath path(Tree t) {return TreePath.getPath(unit,t);}
    TypeKind type(Tree t) {return trees.getTypeMirror(path(t)).getKind();}
    boolean local(Element e) {
        return e!=null && visible.containsKey(e) && names.getOrDefault(e.getSimpleName().toString(),0)==1;
    }
    boolean identifier(Tree t) {
        return t instanceof IdentifierTree && local(trees.getElement(path(t)));
    }
    boolean length(Tree t) {
        return t instanceof MemberSelectTree m && m.getIdentifier().contentEquals("length")
            && identifier(m.getExpression()) && type(m.getExpression())==TypeKind.ARRAY;
    }
    boolean pure(ExpressionTree x) {
        if(type(x)!=TypeKind.INT && type(x)!=TypeKind.BOOLEAN) return false;
        if(x instanceof LiteralTree || identifier(x) || length(x)) return true;
        if(x instanceof ParenthesizedTree p) return pure(p.getExpression());
        if(x instanceof UnaryTree u) return switch(u.getKind()) {
            case LOGICAL_COMPLEMENT, UNARY_MINUS -> pure(u.getExpression()); default -> false; };
        if(x instanceof ConditionalExpressionTree c) return pure(c.getCondition()) && pure(c.getTrueExpression()) && pure(c.getFalseExpression());
        if(x instanceof BinaryTree b) return pure(b.getLeftOperand()) && pure(b.getRightOperand());
        return false;
    }
    void offer(Tree t,String op,String arg,String after) {
        String before=src(t);
        if(before.equals(after) || !before.matches("[a-zA-Z0-9_ .!<>=&|%+*/()?:-]{1,150}") || before.contains("/*") || before.contains("//")) return;
        StringJoiner scope=new StringJoiner(",");
        for(var entry:visible.entrySet()) {
            Element e=entry.getKey();
            if(local(e))scope.add(e+":"+e.asType()+"@"+start(entry.getValue()));
        }
        System.out.printf("%s\t%s\t%d\t%d\t%d\t%s\t%s\t%s\t%s\t%s\t%s\t%s%n",file,key,start(t),end(t),
            unit.getLineMap().getLineNumber(start(t)), t.getKind(), type(t),scope,op,arg,before,after);
    }
    boolean logical(BinaryTree b) {
        return b.getKind()==Tree.Kind.CONDITIONAL_AND || b.getKind()==Tree.Kind.CONDITIONAL_OR;
    }
    String op(BinaryTree b) {return b.getKind()==Tree.Kind.CONDITIONAL_AND?"&&":"||";}
    void inspect(ExpressionTree x) {
        if(x instanceof ParenthesizedTree p) {inspect(p.getExpression());return;}
        if(x instanceof ConditionalExpressionTree c) {
            inspect(c.getTrueExpression());inspect(c.getFalseExpression());return;
        }
        if(!(x instanceof BinaryTree b)) return;
        ExpressionTree l=b.getLeftOperand(), r=b.getRightOperand();
        if(logical(b)) {
            String other=op(b).equals("&&")?"||":"&&";
            // Parentheses preserve the original subtree boundaries when operator precedence changes.
            String left=l instanceof BinaryTree inner && logical(inner)?"("+src(l)+")":src(l);
            String right=r instanceof BinaryTree inner && logical(inner)?"("+src(r)+")":src(r);
            offer(b,"logic",other,left+" "+other+" "+right);
            if(l instanceof BinaryTree a && logical(a) && !op(a).equals(op(b))) {
                offer(b,"regroup","right",src(a.getLeftOperand())+" "+op(a)+" ("+src(a.getRightOperand())+" "+op(b)+" "+src(r)+")");
            }
            if(r instanceof BinaryTree a && logical(a) && !op(a).equals(op(b))) {
                offer(b,"regroup","left","("+src(l)+" "+op(b)+" "+src(a.getLeftOperand())+") "+op(a)+" "+src(a.getRightOperand()));
            }
        }
        if(type(b)==TypeKind.INT && (b.getKind()==Tree.Kind.DIVIDE || b.getKind()==Tree.Kind.REMAINDER) && identifier(l)) {
            if(identifier(r)) {
                String operator=b.getKind()==Tree.Kind.DIVIDE?"%":"/";
                offer(b,"arithmetic",operator,src(l)+" "+operator+" "+src(r));
            }
            if(length(r)) for(Element e:visible.keySet()) {
                if(local(e) && e.asType().getKind()==TypeKind.INT && !e.equals(trees.getElement(path(l))))
                    offer(r,"divisor",e.toString(),e.toString());
            }
        }
        if(b.getKind()==Tree.Kind.MULTIPLY && type(b)==TypeKind.INT) {
            for(ExpressionTree term:List.of(l,r)) if(length(term)) {
                for(String sign:List.of("+","-"))offer(term,"offset",sign+"1","("+src(term)+" "+sign+" 1)");
            }
        }
        inspect(l);inspect(r);
    }
    @Override public Void visitMethod(MethodTree m,Void v) {
        if(method!=null || m.getBody()==null || m.getReturnType()==null)return null;
        Element e=trees.getElement(getCurrentPath());
        if(e==null || e.getKind()!=ElementKind.METHOD)return null;
        key=e.getEnclosingElement()+"."+e;method=m;names.clear();visible.clear();
        new TreeScanner<Void,Void>() {
            public Void visitVariable(VariableTree t,Void v) {
                names.merge(t.getName().toString(),1,Integer::sum);return super.visitVariable(t,v);
            }
        }.scan(m,null);
        for(VariableTree arg:m.getParameters())visible.put(trees.getElement(path(arg)),arg);
        // Only initialized declarations in the enclosing method body, never sibling block locals.
        for(StatementTree st:m.getBody().getStatements()) {
            if(st instanceof VariableTree var && var.getInitializer()!=null)visible.put(trees.getElement(path(var)),var);
            else scan(st,null);
        }
        method=null;return null;
    }
    @Override public Void visitReturn(ReturnTree n,Void v) {
        if(method!=null && n.getExpression()!=null && pure(n.getExpression()))inspect(n.getExpression());
        return null;
    }
    @Override public Void visitIf(IfTree n,Void v) {
        ExpressionTree expr=n.getCondition();
        while(expr instanceof ParenthesizedTree p)expr=p.getExpression();
        if(method!=null && identifier(expr) && type(expr)==TypeKind.BOOLEAN &&
            trees.getElement(path(expr)).getKind()==ElementKind.PARAMETER) {
            for(Element e:visible.keySet())if(local(e) && e.getKind()==ElementKind.PARAMETER && e.asType().getKind()==TypeKind.BOOLEAN && !e.equals(trees.getElement(path(expr)))) {
                for(String op:List.of("&&","||")) for(String sign:List.of("","!"))
                    offer(expr,"guard",op+sign+e,src(expr)+" "+op+" "+sign+e);
            }
        }
        return super.visitIf(n,v);
    }
    @Override public Void visitAssignment(AssignmentTree n,Void v) {
        ExpressionTree x=n.getExpression();
        if(method!=null && identifier(n.getVariable()) && type(n.getVariable())==TypeKind.INT &&
            trees.getElement(path(n.getVariable())).getKind()==ElementKind.LOCAL_VARIABLE &&
            x instanceof LiteralTree && src(x).matches("[01]") && getCurrentPath().getParentPath().getLeaf() instanceof ExpressionStatementTree) {
            boolean branch=false, loop=false;
            for(TreePath p=getCurrentPath();p!=null;p=p.getParentPath()) {
                Tree t=p.getLeaf();
                if(t instanceof IfTree) branch=true;
                if(t instanceof ForLoopTree || t instanceof EnhancedForLoopTree || t instanceof WhileLoopTree || t instanceof DoWhileLoopTree)loop=true;
            }
            if(branch && loop)offer(x,"reset",src(x).equals("0")?"1":"0",src(x).equals("0")?"1":"0");
        }
        return null;
    }
    @Override public Void visitLambdaExpression(LambdaExpressionTree n,Void v){return null;}
    @Override public Void visitClass(ClassTree n,Void v){return method==null?super.visitClass(n,v):null;}
    @Override public Void visitBlock(BlockTree n,Void v){return method==null?null:super.visitBlock(n,v);}
    public static void main(String[] files) throws Exception {
        var compiler=ToolProvider.getSystemJavaCompiler();
        var errors=new DiagnosticCollector<JavaFileObject>();
        try(var fm=compiler.getStandardFileManager(errors,Locale.ROOT,StandardCharsets.UTF_8)) {
            var task=(JavacTask)compiler.getTask(null,fm,errors,List.of("-proc:none","-classpath",".","-sourcepath","."),null,fm.getJavaFileObjects(files));
            var units=task.parse();task.analyze();
            for(var d:errors.getDiagnostics())if(d.getKind()==Diagnostic.Kind.ERROR)throw new IllegalArgumentException(d.getCode());
            for(var unit:units)new Nodes(Trees.instance(task),unit).scan(unit,null);
        }
    }
}
