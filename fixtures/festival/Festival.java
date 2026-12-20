final class Festival {
    static int finish(String program) {
        int runtime = 0;
        runtime = Stage.runtime(Program.parse(program));
        return runtime;
    }
}
