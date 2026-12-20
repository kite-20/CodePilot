import java.util.*;

public final class TrainingRegression {
    public static void main(String[] args) {
        Object actual0 = Training.longest(new boolean[]{true,true,true,false,true});
        if (!Objects.equals(actual0, 3)) {
            throw new AssertionError("Training case 0: expected " + 3 + ", got " + actual0);
        }
        Object actual1 = Training.longest(new boolean[]{false});
        if (!Objects.equals(actual1, 0)) {
            throw new AssertionError("Training case 1: expected " + 0 + ", got " + actual1);
        }
        Object actual2 = Training.longest(new boolean[]{});
        if (!Objects.equals(actual2, 0)) {
            throw new AssertionError("Training case 2: expected " + 0 + ", got " + actual2);
        }
        Object actual3 = Training.longest(new boolean[]{true,false,true});
        if (!Objects.equals(actual3, 1)) {
            throw new AssertionError("Training case 3: expected " + 1 + ", got " + actual3);
        }
        System.out.println("PASS regression");
    }
}
